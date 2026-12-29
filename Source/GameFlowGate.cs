#nullable enable
using System.Linq;
using Microsoft.Xna.Framework.Input;

namespace MonoRC;

/// <summary>Top-level game flow states (normal flow vs test scene).</summary>
internal enum GameFlowState
{
    SplashMonoGame,
    Title,
    Intro,
    MainMenu,
    Options,
    Placeholder,
    Test,
}

/// <summary>
/// Gate for test-scene-only shortcuts: drive-profile switching
/// (O = Onroad, D = Drift) and body-shell cycling (B) exist ONLY in
/// the test scene (--test). In the normal flow (splash, title, intro,
/// main menu, options, placeholders) those keys must not change the
/// drive profile or the mounted shell -- and they do not even count
/// as "any key" to skip splash/title/intro, so pressing them there
/// has no effect at all. The intro keeps its designed Drift profile
/// and the menu backdrop keeps the default shell.
/// </summary>
internal static class GameFlowGate
{
    public static bool TestSceneShortcutsEnabled(GameFlowState state) =>
        state == GameFlowState.Test;

    public static bool IsTestSceneOnlyKey(Keys key) =>
        key is Keys.B or Keys.O or Keys.D;

    /// <summary>
    /// True when a newly pressed key may skip splash/title/intro.
    /// Test-scene-only keys (B/O/D) never skip: outside the test scene
    /// they are inert.
    /// </summary>
    public static bool AnySkipKeyPressed(Keys[] current, Keys[] previous) =>
        current.Any(key => !previous.Contains(key) && !IsTestSceneOnlyKey(key));
}
