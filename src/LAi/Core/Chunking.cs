using System.Text.RegularExpressions;

namespace LAi.Core;

public static partial class Chunking
{
    public const int Target = 1000;
    public const int Overlap = 160;
    public const int Maximum = 4000;

    public static List<string> Split(string text)
    {
        var results = new List<string>();
        var headings = new List<(int Level, string Text)>();
        var blocks = new List<string>();
        var paragraph = new List<string>();
        string? fence = null;
        void FlushParagraph()
        {
            if (paragraph.Count == 0) return;
            blocks.Add(string.Join('\n', paragraph).Trim());
            paragraph.Clear();
        }
        void FlushSection()
        {
            FlushParagraph();
            var header = string.Join('\n', headings.Select(h => h.Text));
            var current = new List<string>();
            void Emit()
            {
                if (current.Count > 0)
                    results.Add(string.Join("\n\n", new[] { header }.Concat(current).Where(s => s.Length > 0)));
            }
            foreach (var block in blocks)
            foreach (var piece in SplitBlock(block, Maximum - header.Length - 4))
            {
                if (current.Count > 0 && header.Length + current.Sum(p => p.Length + 2) + piece.Length > Target)
                {
                    var last = current[^1];
                    Emit();
                    current.Clear();
                    if (last.Length <= Overlap && header.Length + last.Length + piece.Length + 4 <= Maximum)
                        current.Add(last);
                }
                current.Add(piece);
            }
            Emit();
            blocks.Clear();
        }
        foreach (var line in text.Trim().Replace("\r\n", "\n").Split('\n'))
        {
            var marker = FenceRegex().Match(line);
            if (marker.Success)
            {
                if (fence is null) { FlushParagraph(); fence = marker.Groups[1].Value; paragraph.Add(line); }
                else
                {
                    paragraph.Add(line);
                    if (marker.Groups[1].Value[0] == fence[0] && marker.Groups[1].Length >= fence.Length
                        && string.IsNullOrWhiteSpace(line[marker.Length..]))
                    { FlushParagraph(); fence = null; }
                }
                continue;
            }
            if (fence is not null) { paragraph.Add(line); continue; }
            var heading = HeadingRegex().Match(line);
            if (heading.Success)
            {
                FlushSection();
                int level = heading.Groups[1].Length;
                headings.RemoveAll(h => h.Level >= level);
                headings.Add((level, line[..Math.Min(300, line.Length)]));
            }
            else if (string.IsNullOrWhiteSpace(line)) FlushParagraph();
            else paragraph.Add(line);
        }
        FlushSection();
        return results;
    }

    private static IEnumerable<string> SplitBlock(string block, int maximum)
    {
        if (block.Length <= maximum) { yield return block; yield break; }
        var lines = block.Split('\n').ToList();
        var marker = FenceRegex().Match(lines[0]);
        string opener = "", closer = "";
        if (marker.Success)
        {
            var original = marker.Groups[1].Value;
            closer = new string(original[0], Math.Min(8, original.Length));
            opener = closer + lines[0][marker.Length..].Trim()[..Math.Min(80, lines[0][marker.Length..].Trim().Length)];
            lines.RemoveAt(0);
            if (lines.Count > 0 && lines[^1].Trim().StartsWith(original, StringComparison.Ordinal)
                && lines[^1].Trim().All(c => c == original[0])) lines.RemoveAt(lines.Count - 1);
        }
        int allowance = maximum - opener.Length - closer.Length - 2;
        var parts = new List<string>();
        string current = "";
        foreach (var input in lines)
        {
            string line = input;
            while (line.Length > allowance)
            {
                if (current.Length > 0) { parts.Add(current); current = ""; }
                parts.Add(line[..allowance]); line = line[allowance..];
            }
            if (current.Length > 0 && current.Length + line.Length + 1 > allowance)
            { parts.Add(current); current = ""; }
            current = current.Length > 0 ? current + "\n" + line : line;
        }
        if (current.Length > 0) parts.Add(current);
        foreach (var part in parts) yield return opener.Length > 0 ? $"{opener}\n{part}\n{closer}" : part;
    }

    [GeneratedRegex(@"^\s{0,3}(`{3,}|~{3,})")] private static partial Regex FenceRegex();
    [GeneratedRegex(@"^(#{1,6})\s+(.+?)\s*#*\s*$")] private static partial Regex HeadingRegex();
}
