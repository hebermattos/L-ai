using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace LAi.Core;

public static class Json
{
    public static readonly JsonSerializerOptions Options = new(JsonSerializerDefaults.Web)
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        WriteIndented = true
    };
    public static string Serialize<T>(T value) => JsonSerializer.Serialize(value, Options);
    public static string Hash(string value) => Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(value)));
}

public sealed class RagException(string message, Exception? inner = null) : Exception(message, inner);
public sealed class SourceException(string message) : Exception(message);
public sealed record Collection(string Id, string Name, string Description);
public sealed record DocumentInfo(string Id, string Source, string Title, string Digest);
public sealed record StoredDocument(string Id, string CollectionId, string Source, string Title, string Body);
public sealed record Message(string Role, string Content);
public sealed record Passage(string PassageId, string Title, string Source, string Content,
    double Score, double? SemanticScore = null, int? KeywordRank = null,
    string[]? MatchedIdentifiers = null, string RetrievalMethod = "hybrid", string? Label = null);
public sealed record ChatResult(string Answer, IReadOnlyList<Passage> Sources);
public sealed record ExtractedDocument(string Source, string Title, string Body, string Author = "");
public sealed record PageState(string Hash, string FileId, string Status);
public sealed record AppSettings(string IndexPath, string OllamaUrl, string EmbeddingModel, string ChatModel)
{
    public static AppSettings FromEnvironment() => new(
        Environment.GetEnvironmentVariable("L_AI_INDEX_PATH") ?? "knowledge/rag.sqlite3",
        Environment.GetEnvironmentVariable("OLLAMA_BASE_URL") ?? "http://127.0.0.1:11434",
        Environment.GetEnvironmentVariable("L_AI_EMBED_MODEL") ?? "nomic-embed-text",
        Environment.GetEnvironmentVariable("L_AI_CHAT_MODEL") ?? "lai");
}
