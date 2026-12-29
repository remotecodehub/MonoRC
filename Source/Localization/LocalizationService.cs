#nullable enable
using System;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Resources;
using System.Text.Json;

[assembly: System.Resources.NeutralResourcesLanguage("en-US")]

namespace MonoRC.Localization;

/// <summary>
/// Language selection stored in the user settings file. "auto" follows the
/// system culture; "en-US" / "pt-BR" ignore the system culture.
/// </summary>
public enum LanguageOverride
{
    Auto,
    English,
    PortugueseBrazil,
}

/// <summary>
/// Pure culture resolution, kept separate from IO so it can be unit tested:
/// an explicit override wins; otherwise pt-BR systems get pt-BR and every
/// other system culture falls back to en-US (per the game specification).
/// </summary>
public static class CultureResolver
{
    public static readonly CultureInfo English = CultureInfo.GetCultureInfo("en-US");
    public static readonly CultureInfo PortugueseBrazil = CultureInfo.GetCultureInfo("pt-BR");

    public static CultureInfo Resolve(LanguageOverride languageOverride, CultureInfo? systemCulture)
    {
        return languageOverride switch
        {
            LanguageOverride.English => English,
            LanguageOverride.PortugueseBrazil => PortugueseBrazil,
            _ => string.Equals(systemCulture?.Name, PortugueseBrazil.Name,
                    StringComparison.OrdinalIgnoreCase)
                ? PortugueseBrazil
                : English,
        };
    }

    public static LanguageOverride ParseOverride(string? value) =>
        value?.Trim().ToLowerInvariant() switch
        {
            "en-us" or "en" or "english" => LanguageOverride.English,
            "pt-br" or "pt" or "portuguese" or "português" => LanguageOverride.PortugueseBrazil,
            _ => LanguageOverride.Auto,
        };

    public static string ToStorageValue(LanguageOverride value) => value switch
    {
        LanguageOverride.English => "en-US",
        LanguageOverride.PortugueseBrazil => "pt-BR",
        _ => "auto",
    };
}

/// <summary>
/// String localization backed by standard .NET .resx resources
/// (Strings.resx = en-US fallback, Strings.pt-BR.resx = pt-BR satellite).
/// The override is persisted as JSON in the per-user settings file and is
/// applied immediately, without restarting the game.
/// </summary>
public sealed class LocalizationService
{
    private readonly ResourceManager _resources;
    private readonly string? _settingsPath;
    private readonly CultureInfo _systemCulture;

    public LanguageOverride Override { get; private set; }
    public CultureInfo Culture { get; private set; }

    public LocalizationService(Assembly? assembly = null, string? settingsPath = null,
        CultureInfo? systemCulture = null)
    {
        _resources = new ResourceManager("MonoRC.Localization.Strings",
            assembly ?? typeof(LocalizationService).Assembly);
        _settingsPath = settingsPath ?? DefaultSettingsPath();
        _systemCulture = systemCulture ?? CultureInfo.CurrentUICulture;
        Override = LoadOverride();
        Culture = CultureResolver.Resolve(Override, _systemCulture);
    }

    public static string? DefaultSettingsPath()
    {
        try
        {
            string root = Environment.GetFolderPath(
                Environment.SpecialFolder.ApplicationData);
            if (string.IsNullOrEmpty(root))
                return null;
            return Path.Combine(root, "MonoRC", "settings.json");
        }
        catch
        {
            return null;
        }
    }

    private LanguageOverride LoadOverride()
    {
        try
        {
            if (_settingsPath == null || !File.Exists(_settingsPath))
                return LanguageOverride.Auto;
            using var stream = File.OpenRead(_settingsPath);
            using var document = JsonDocument.Parse(stream);
            if (document.RootElement.TryGetProperty("language", out var language))
                return CultureResolver.ParseOverride(language.GetString());
        }
        catch
        {
            // A corrupt/unreadable settings file must never block startup.
        }
        return LanguageOverride.Auto;
    }

    /// <summary>Apply (and persist) a new override, effective immediately.</summary>
    public void SetOverride(LanguageOverride value)
    {
        Override = value;
        Culture = CultureResolver.Resolve(Override, _systemCulture);
        try
        {
            if (_settingsPath == null)
                return;
            Directory.CreateDirectory(Path.GetDirectoryName(_settingsPath)!);
            File.WriteAllText(_settingsPath,
                JsonSerializer.Serialize(new
                {
                    language = CultureResolver.ToStorageValue(value),
                }));
        }
        catch
        {
            // Persistence is best-effort (e.g. browser sandbox); the
            // in-memory choice still applies for this session.
        }
    }

    public string Get(string key) =>
        _resources.GetString(key, Culture) ?? key;
}
