var builder = DistributedApplication.CreateBuilder(args);
var db = builder.AddPostgres("pg")
    .WithImage("postgis/postgis", "17-3.5")
    .WithDataVolume()
    .AddDatabase("station");
var authority = builder.AddParameter("station-authority");
var client = builder.AddParameter("station-client");
var secret = builder.AddParameter("station-secret", secret:true);
builder.AddProject<Projects.Web>("web").WithReference(db).WaitFor(db)
    .WithEnvironment("Database__Initialize","true")
    .WithEnvironment("Database__Spatial","true")
    .WithEnvironment("Database__SeedSamples","true")
    .WithEnvironment("Oidc__Authority",authority)
    .WithEnvironment("Oidc__ClientId",client)
    .WithEnvironment("Oidc__ClientSecret",secret);
builder.Build().Run();
