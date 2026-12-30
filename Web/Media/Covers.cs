using SkiaSharp;
namespace Web.Media;

public sealed class Covers(IWebHostEnvironment env, IConfiguration config)
{
    private readonly string root = Path.GetFullPath(config["Media:Root"] ?? "data/images", env.ContentRootPath);
    private readonly SemaphoreSlim slots = new(2);
    public string FileFor(Studio studio, string variant) => Path.Combine(root, studio.PhotoKey?.ToString("N") ?? studio.Id.ToString(), variant+".webp");
    public bool Exists(Studio studio) => File.Exists(FileFor(studio,"thumb"));

    public async Task Save(Guid id, IFormFile file, CancellationToken ct)
    {
        if (file.Length is <= 0 or > 6_291_456) throw new InvalidDataException();
        await slots.WaitAsync(ct);
        try
        {
            await using var input = file.OpenReadStream();
            using var encoded = new MemoryStream();
            await input.CopyToAsync(encoded,ct);
            using var data = SKData.CreateCopy(encoded.ToArray());
            using var codec = SKCodec.Create(data);
            if (codec is null || codec.EncodedFormat is not (SKEncodedImageFormat.Jpeg or SKEncodedImageFormat.Png or SKEncodedImageFormat.Webp)
                || (long)codec.Info.Width * codec.Info.Height > 16_000_000
                || Math.Max(codec.Info.Width,codec.Info.Height) > 8192)
                throw new InvalidDataException();
            using var image = SKBitmap.Decode(codec) ?? throw new InvalidDataException();
            Directory.CreateDirectory(root);
            var stage = Directory.CreateDirectory(Path.Combine(root, Guid.NewGuid().ToString("N")));
            try
            {
                foreach (var (variant,width,quality) in new[]{("full",1920,86),("thumb",640,80)})
                {
                    var ratio = Math.Min(1d, (double)width/Math.Max(image.Width,image.Height));
                    using var resized = image.Resize(new SKSizeI(Math.Max(1,(int)Math.Round(image.Width*ratio)),
                        Math.Max(1,(int)Math.Round(image.Height*ratio))), new SKSamplingOptions(SKCubicResampler.Mitchell))
                        ?? throw new InvalidDataException();
                    using var result = resized.Encode(SKEncodedImageFormat.Webp,quality) ?? throw new InvalidDataException();
                    await File.WriteAllBytesAsync(Path.Combine(stage.FullName,variant+".webp"),result.ToArray(),ct);
                }
                Directory.Move(stage.FullName, Path.Combine(root,id.ToString("N")));
            }
            finally { if (Directory.Exists(stage.FullName)) Directory.Delete(stage.FullName, true); }
        }
        finally { slots.Release(); }
    }
}
