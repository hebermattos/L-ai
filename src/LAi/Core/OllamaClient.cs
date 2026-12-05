using System.Net.Http.Json;
using System.Text.Json;

namespace LAi.Core;

public interface IOllama
{
    Task<List<double[]>> EmbedAsync(IReadOnlyList<string> texts, CancellationToken cancellationToken = default);
    Task<string> ChatAsync(string model, IReadOnlyList<Message> messages, CancellationToken cancellationToken = default);
}

public sealed class OllamaClient : IOllama, IDisposable
{
    private readonly HttpClient client;
    private readonly string model;
    public OllamaClient(string url, string model, HttpMessageHandler? handler = null)
    {
        this.model = model;
        client = new HttpClient(handler ?? new SocketsHttpHandler { UseProxy = false })
        { BaseAddress = new Uri(url.TrimEnd('/') + "/"), Timeout = TimeSpan.FromMinutes(5) };
    }
    public async Task<List<double[]>> EmbedAsync(IReadOnlyList<string> texts, CancellationToken cancellationToken = default)
    {
        var output = new List<double[]>();
        foreach (var batch in texts.Chunk(32))
        {
            using var response = await client.PostAsJsonAsync("api/embed", new { model, input = batch }, cancellationToken);
            await CheckAsync(response, cancellationToken);
            using var payload = await ReadAsync(response, cancellationToken);
            if (!payload.RootElement.TryGetProperty("embeddings", out var embeddings) || embeddings.ValueKind != JsonValueKind.Array
                || embeddings.GetArrayLength() != batch.Length) throw new RagException("Ollama retornou embeddings inválidos.");
            foreach (var vector in embeddings.EnumerateArray())
            {
                if (vector.ValueKind != JsonValueKind.Array) throw new RagException("Embedding inválido.");
                var values = vector.EnumerateArray().Select(v => v.GetDouble()).ToArray();
                if (values.Length == 0 || values.Any(v => !double.IsFinite(v))) throw new RagException("Embedding vazio ou não finito.");
                if (output.Count > 0 && output[0].Length != values.Length) throw new RagException("Dimensões de embedding inconsistentes.");
                output.Add(values);
            }
        }
        return output;
    }
    public async Task<string> ChatAsync(string model, IReadOnlyList<Message> messages, CancellationToken cancellationToken = default)
    {
        using var response = await client.PostAsJsonAsync("api/chat", new { model, stream = false, messages }, cancellationToken);
        await CheckAsync(response, cancellationToken);
        using var payload = await ReadAsync(response, cancellationToken);
        if (!payload.RootElement.TryGetProperty("message", out var message) || !message.TryGetProperty("content", out var content)
            || content.ValueKind != JsonValueKind.String || string.IsNullOrWhiteSpace(content.GetString()))
            throw new RagException("Ollama retornou uma resposta vazia.");
        return content.GetString()!;
    }
    private static async Task<JsonDocument> ReadAsync(HttpResponseMessage response, CancellationToken ct)
    {
        try { return JsonDocument.Parse(await response.Content.ReadAsStringAsync(ct)); }
        catch (JsonException ex) { throw new RagException("JSON inválido do Ollama.", ex); }
    }
    private static async Task CheckAsync(HttpResponseMessage response, CancellationToken ct)
    {
        if (!response.IsSuccessStatusCode)
        {
            var text = await response.Content.ReadAsStringAsync(ct);
            throw new RagException($"Ollama HTTP {(int)response.StatusCode}: {text[..Math.Min(300, text.Length)]}");
        }
    }
    public void Dispose() => client.Dispose();
}
