using MailKit;
using MailKit.Net.Smtp;
using MailKit.Security;
using MimeKit;
using Microsoft.EntityFrameworkCore;

namespace Web.Infrastructure;

// One notification per submission version. A delivery failure never rolls back the application.
public sealed class ReviewMailer(IDbContextFactory<StationDb> factory, IConfiguration config,
    ILogger<ReviewMailer> log) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var mode = config["ReviewMail:Mode"];
        if (mode is not ("Pickup" or "Smtp")) return;
        while (!stoppingToken.IsCancellationRequested)
        {
            try { if (await SendOne(mode,stoppingToken)) continue; }
            catch (Exception e) when (!stoppingToken.IsCancellationRequested)
            {
                log.LogWarning("Review mail queue unavailable ({Type})", e.GetType().Name);
            }
            await Task.Delay(TimeSpan.FromSeconds(5),stoppingToken);
        }
    }

    private async Task<bool> SendOne(string mode, CancellationToken ct)
    {
        await using var db = await factory.CreateDbContextAsync(ct);
        await using var tx = await db.Database.BeginTransactionAsync(ct);
        var jobs = await db.ReviewEvents.FromSqlRaw("""
            SELECT * FROM "ReviewEvents" WHERE "MailState"='queued' AND "NextTry"<=now()
            ORDER BY "NextTry","Id" LIMIT 1 FOR UPDATE SKIP LOCKED
            """).ToListAsync(ct);
        if (jobs.Count == 0) return false;
        var job = jobs.Single();
        var pending = await db.Studios.AnyAsync(s => s.Id == job.StudioId && s.Version == job.Version
            && s.State == "pending",ct);
        if (!pending) job.MailState = "superseded";
        else
        {
            job.Attempts++;
            try
            {
                var cfg = config.GetSection("ReviewMail");
                var root = new Uri(cfg["Site"]!);
                if (mode == "Smtp" && root.Scheme != "https") throw new InvalidOperationException();
                var link = new Uri(root,"/admin?state=pending&q=%23"+job.StudioId);
                var message = new MimeMessage
                {
                    Subject = $"绿荫创客驿站 · 场地 #{job.StudioId} 等待审核",
                    Body = new TextPart("plain")
                    {
                        Text = $"有新的场地申请，请登录管理员账号查看。\n{link}\n\n申请版本 {job.Version}，请以后台最新状态为准。"
                    }
                };
                message.From.Add(new MailboxAddress("绿荫创客驿站",cfg["From"]!));
                message.To.Add(MailboxAddress.Parse(cfg["Admin"]!));
                using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
                timeout.CancelAfter(TimeSpan.FromSeconds(20));
                if (mode == "Pickup")
                {
                    var directory = Directory.CreateDirectory(cfg["Directory"]!).FullName;
                    var path = Path.Combine(directory,Guid.NewGuid().ToString("N")+".eml");
                    await message.WriteToAsync(path,timeout.Token);
                    job.MailState = "preview";
                }
                else
                {
                    var port = cfg.GetValue("Port",587);
                    var security = cfg["Security"] switch
                    {
                        "SslOnConnect" => SecureSocketOptions.SslOnConnect,
                        "StartTls" => SecureSocketOptions.StartTls,
                        "Auto" or "" or null => port == 465 ? SecureSocketOptions.SslOnConnect : SecureSocketOptions.StartTls,
                        _ => throw new InvalidOperationException("Unsupported mail security setting")
                    };
                    using var client = new SmtpClient();
                    await client.ConnectAsync(cfg["Host"]!,port,security,timeout.Token);
                    await client.AuthenticateAsync(cfg["User"]!,cfg["Password"]!,timeout.Token);
                    await client.SendAsync(message,timeout.Token);
                    job.MailState = "sent";
                    // Once the relay accepts the message, disconnect errors must not queue a duplicate.
                    try { await client.DisconnectAsync(true,timeout.Token); }
                    catch (Exception) { log.LogDebug("Mail server closed connection after delivery."); }
                }
            }
            catch (Exception e) when (!ct.IsCancellationRequested)
            {
                job.MailState = job.Attempts >= 5 ? "failed" : "queued";
                job.NextTry = DateTime.UtcNow.AddMinutes(Math.Pow(2,job.Attempts-1));
                log.LogWarning("Mail job {Id} attempt {Attempt} failed ({Type})",job.Id,job.Attempts,e.GetType().Name);
            }
        }
        await db.SaveChangesAsync(ct);
        await tx.CommitAsync(ct);
        return true;
    }
}
