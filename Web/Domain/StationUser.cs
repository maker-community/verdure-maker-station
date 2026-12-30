namespace Web;

public sealed class StationUser
{
    public Guid Id { get; set; }
    public required string Issuer { get; set; }
    public required string Subject { get; set; }
    public required string UserName { get; set; }
    public required string DisplayName { get; set; }
    public string? Email { get; set; }
    public bool EmailVerified { get; set; }
    public required string[] Roles { get; set; }
    public DateTime CreatedAt { get; set; }
    public DateTime LastLoginAt { get; set; }
}

public sealed class SavedStudio
{
    public Guid UserId { get; set; }
    public int StudioId { get; set; }
    public DateTime SavedAt { get; set; }
}

public sealed class StationSession
{
    public Guid Id { get; set; }
    public Guid UserId { get; set; }
    public DateTime ExpiresAt { get; set; }
}
