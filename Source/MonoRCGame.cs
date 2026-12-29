#nullable enable
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Microsoft.Xna.Framework.Input;
using MonoRC.Localization;
using MonoRC.Scenes;
using FlowState = MonoRC.GameFlowState;

namespace MonoRC;

/// <summary>
/// Game flow: without arguments the game opens with the MonoGame splash,
/// the game title screen, a short slow-motion drift intro (real-time
/// cinematic using the test track scene, with the scratched Vegapunk title
/// overlaid), then the main menu. The test scene only runs directly when
/// "--test" is passed on the command line (the em-dash spelling "—test"
/// the user wrote is also accepted). Deterministic capture env vars keep
/// working for validation and imply the test scene.
/// </summary>
public class MonoRCGame : Game
{
    private const float SplashSeconds = 1.6f;
    private const float TitleSeconds = 1.8f;
    private const float IntroSeconds = 4.5f; // 3-5 s slow-motion drift
    private const float IntroTimeScale = 0.35f;

    private readonly GraphicsDeviceManager _graphics;
    private readonly bool _testMode;
    private readonly LocalizationService _localization;
    private TrackPreviewScene _preview = null!;
    private SpriteBatch _spriteBatch = null!;
    private Texture2D _pixel = null!;
    private SpriteFont _titleFont = null!;      // Vegapunk, scratched variant
    private SpriteFont _menuFont = null!;       // Vegapunk, scratched source
    private SpriteFont _menuFontClean = null!;  // derived clean (no-scratch) variant
    private Texture2D _monoGameSplash = null!;  // classic official MonoGame splash
    private FlowState _state;
    private float _stateTime;
    private int _menuIndex;
    private int _optionsIndex;
    private string _placeholderTitleKey = "GarageTitle";
    private KeyboardState _previous;
    private MouseState _previousMouse;
    private readonly List<Rectangle> _menuRects = new();
    private readonly List<Rectangle> _optionsRects = new();

    private readonly string _captureDirectory = Environment.GetEnvironmentVariable("MONORC_CAPTURE_DIR") ?? "";
    private int _captureFrame;
    private readonly string _driftCaptureDirectory =
        Environment.GetEnvironmentVariable("MONORC_DRIFT_CAPTURE_DIR") ?? "";
    private float _driftCaptureTime;
    private int _driftCaptureShot;
    private bool _driftCaptureDue;
    private readonly string _shellCaptureDirectory =
        Environment.GetEnvironmentVariable("MONORC_SHELL_CAPTURE_DIR") ?? "";
    private int _shellCaptureFrame;
    private readonly string _wheelCaptureDirectory =
        Environment.GetEnvironmentVariable("MONORC_WHEEL_CAPTURE_DIR") ?? "";
    private int _wheelCaptureFrame;
    // Deterministic game-flow validation capture: steps through splash,
    // title, intro, menu (pt-BR), menu (en-US) and options, saving one
    // frame per stage, then exits. Inert unless the env var is set.
    private readonly string _flowCaptureDirectory =
        Environment.GetEnvironmentVariable("MONORC_FLOW_CAPTURE_DIR") ?? "";
    private int _flowCaptureFrame;
    private int _flowCaptureShot;

    public MonoRCGame(string[]? args = null)
    {
        bool captureMode = _captureDirectory.Length > 0
            || _driftCaptureDirectory.Length > 0
            || _shellCaptureDirectory.Length > 0
            || _wheelCaptureDirectory.Length > 0;
        _testMode = captureMode || HasTestFlag(args);
        string? settingsPath = Environment.GetEnvironmentVariable("MONORC_SETTINGS_PATH");
        _localization = new LocalizationService(settingsPath:
            string.IsNullOrEmpty(settingsPath) ? null : settingsPath);
        _state = _testMode ? FlowState.Test : FlowState.SplashMonoGame;
        _graphics = new GraphicsDeviceManager(this)
        {
            GraphicsProfile = GraphicsProfile.HiDef,
            PreferredBackBufferWidth = 1280,
            PreferredBackBufferHeight = 720,
            PreferMultiSampling = true
        };
        Content.RootDirectory = "Content";
        IsMouseVisible = true;
#if !ANDROID && !IOS && !MONORC_WEB
        Window.AllowUserResizing = true;
#endif
    }

    internal static bool HasTestFlag(string[]? args)
    {
        if (args == null)
            return false;
        foreach (string arg in args)
        {
            // "--test" is the documented flag; "—test" (em dash) is the
            // spelling the user wrote, accepted as an alias.
            if (arg is "--test" or "—test" or "-test")
                return true;
        }
        return false;
    }

    private string L(string key) => _localization.Get(key);

    protected override void LoadContent()
    {
        _preview = new TrackPreviewScene(GraphicsDevice, Content);
        _spriteBatch = new SpriteBatch(GraphicsDevice);
        _pixel = new Texture2D(GraphicsDevice, 1, 1);
        _pixel.SetData(new[] { Color.White });
        _titleFont = Content.Load<SpriteFont>("Fonts/VegapunkTitle");
        _menuFont = Content.Load<SpriteFont>("Fonts/VegapunkMenu");
        _menuFontClean = MakeCleanVariant(_menuFont);
        _monoGameSplash = Content.Load<Texture2D>("Splash/MonoGameSplash");
        if (_flowCaptureDirectory.Length > 0)
            SetFlowCaptureShot(0);
        if (!string.IsNullOrEmpty(_driftCaptureDirectory))
            _preview.PrepareDriftCapture();
        if (!string.IsNullOrEmpty(_shellCaptureDirectory))
            _preview.PrepareShellCapture();
        if (!string.IsNullOrEmpty(_wheelCaptureDirectory))
            _preview.PrepareWheelCapture();
    }

    /// <summary>
    /// The supplied Vegapunk family only ships the scratched (cutout)
    /// Regular style, so the clean menu variant is derived from the same
    /// atlas: the horizontal scratch band inside each glyph is filled by
    /// vertical dilation limited to gaps thinner than the glyph counters,
    /// keeping letter holes (O, A, R...) open. Same metrics, same font.
    /// </summary>
    private SpriteFont MakeCleanVariant(SpriteFont source)
    {
        var texture = source.Texture;
        // The built atlas is DXT3-compressed, so decompress it by
        // rendering it once into a render target and reading that back.
        var pixels = new Color[texture.Width * texture.Height];
        using (var target = new RenderTarget2D(GraphicsDevice,
                   texture.Width, texture.Height))
        {
            GraphicsDevice.SetRenderTarget(target);
            GraphicsDevice.Clear(Color.Transparent);
            using (var batch = new SpriteBatch(GraphicsDevice))
            {
                batch.Begin();
                batch.Draw(texture, Vector2.Zero, Color.White);
                batch.End();
            }
            GraphicsDevice.SetRenderTarget(null);
            target.GetData(pixels);
        }
        var filled = (Color[])pixels.Clone();
        foreach (var glyph in source.Glyphs)
        {
            var bounds = glyph.BoundsInTexture;
            if (bounds.Width <= 0 || bounds.Height <= 0)
                continue;
            int maxGap = Math.Max(2, (int)(bounds.Height * 0.09f));
            for (int x = bounds.Left; x < bounds.Right; x++)
            {
                int runStart = -1;
                for (int y = bounds.Top; y <= bounds.Bottom; y++)
                {
                    bool opaque = y < bounds.Bottom
                        && pixels[y * texture.Width + x].A > 40;
                    if (!opaque && runStart < 0)
                        runStart = y;
                    if ((opaque || y == bounds.Bottom) && runStart >= 0)
                    {
                        int gap = y - runStart;
                        bool boundedAbove = runStart > bounds.Top;
                        bool boundedBelow = y < bounds.Bottom;
                        if (boundedAbove && boundedBelow && gap <= maxGap)
                        {
                            byte alpha = (byte)Math.Min(
                                pixels[(runStart - 1) * texture.Width + x].A,
                                pixels[y * texture.Width + x].A);
                            for (int fy = runStart; fy < y; fy++)
                                filled[fy * texture.Width + x] =
                                    new Color(alpha, alpha, alpha, alpha);
                        }
                        runStart = -1;
                    }
                }
            }
        }
        var cleanTexture = new Texture2D(GraphicsDevice, texture.Width, texture.Height);
        cleanTexture.SetData(filled);
        var glyphBounds = new List<Rectangle>();
        var cropping = new List<Rectangle>();
        var characters = new List<char>();
        var kerning = new List<Vector3>();
        foreach (var glyph in source.Glyphs)
        {
            glyphBounds.Add(glyph.BoundsInTexture);
            cropping.Add(glyph.Cropping);
            characters.Add(glyph.Character);
            kerning.Add(new Vector3(glyph.LeftSideBearing, glyph.Width,
                glyph.RightSideBearing));
        }
        return new SpriteFont(cleanTexture, glyphBounds, cropping, characters,
            source.LineSpacing, source.Spacing, kerning, source.DefaultCharacter);
    }

    private void SetState(FlowState state)
    {
        _state = state;
        _stateTime = 0;
        if (state == FlowState.Intro)
            _preview.PrepareIntro();
        if (state == FlowState.MainMenu)
            _preview.PrepareMenuBackground();
    }

    private void AdvanceFlow()
    {
        switch (_state)
        {
            case FlowState.SplashMonoGame: SetState(FlowState.Title); break;
            case FlowState.Title: SetState(FlowState.Intro); break;
            case FlowState.Intro: SetState(FlowState.MainMenu); break;
        }
    }

    protected override void Update(GameTime gameTime)
    {
        float elapsed = (float)gameTime.ElapsedGameTime.TotalSeconds;
        var keyboard = Keyboard.GetState();
        var mouse = Mouse.GetState();
        bool Pressed(Keys key) => keyboard.IsKeyDown(key) && _previous.IsKeyUp(key);
        bool Clicked() => mouse.LeftButton == ButtonState.Pressed
            && _previousMouse.LeftButton == ButtonState.Released;

        // Test-scene shortcuts (B shell, O/D drive profile, Tab, C...)
        // are gated to the test scene only; the normal flow below never
        // routes input to them.
        if (GameFlowGate.TestSceneShortcutsEnabled(_state))
        {
            UpdateTestScene(keyboard, Pressed, elapsed);
        }
        else
        {
            _stateTime += elapsed;
            // B/O/D are inert outside the test scene: they do not even
            // skip splash/title/intro.
            bool anyKey = GameFlowGate.AnySkipKeyPressed(
                keyboard.GetPressedKeys(), _previous.GetPressedKeys());
            switch (_state)
            {
                case FlowState.SplashMonoGame:
                    if (_stateTime >= SplashSeconds || anyKey || Clicked())
                        AdvanceFlow();
                    break;
                case FlowState.Title:
                    if (_stateTime >= TitleSeconds || anyKey || Clicked())
                        AdvanceFlow();
                    break;
                case FlowState.Intro:
                    // Real-time slow-motion drift cinematic on the test
                    // track (robust across platforms vs a video file).
                    _preview.Update(elapsed * IntroTimeScale);
                    if (_stateTime >= IntroSeconds || anyKey || Clicked())
                        AdvanceFlow();
                    break;
                case FlowState.MainMenu:
                    _preview.Update(elapsed * 0.5f);
                    UpdateMainMenu(Pressed, mouse, Clicked);
                    break;
                case FlowState.Options:
                    _preview.Update(elapsed * 0.5f);
                    UpdateOptions(Pressed, mouse, Clicked);
                    break;
                case FlowState.Placeholder:
                    _preview.Update(elapsed * 0.5f);
                    if (Pressed(Keys.Escape) || Pressed(Keys.Enter) || Clicked())
                        SetState(FlowState.MainMenu);
                    break;
            }
            if (Pressed(Keys.Escape)
                && _state is FlowState.SplashMonoGame or FlowState.Title or FlowState.Intro)
                SetState(FlowState.MainMenu);
#if !ANDROID && !IOS && !MONORC_WEB
            Window.Title = L("GameTitle");
#endif
        }

        _previous = keyboard;
        _previousMouse = mouse;
        base.Update(gameTime);
    }

    private static readonly string[] MenuKeys =
        { "MenuGarage", "MenuRace", "MenuEvents", "MenuOptions", "MenuExit" };

    private void UpdateMainMenu(Func<Keys, bool> pressed, MouseState mouse, Func<bool> clicked)
    {
        if (pressed(Keys.Down) || pressed(Keys.S))
            _menuIndex = (_menuIndex + 1) % MenuKeys.Length;
        if (pressed(Keys.Up) || pressed(Keys.W))
            _menuIndex = (_menuIndex + MenuKeys.Length - 1) % MenuKeys.Length;
        for (int i = 0; i < _menuRects.Count && i < MenuKeys.Length; i++)
        {
            if (_menuRects[i].Contains(mouse.Position))
            {
                _menuIndex = i;
                if (clicked())
                    ActivateMenuItem(i);
            }
        }
        if (pressed(Keys.Enter) || pressed(Keys.Space))
            ActivateMenuItem(_menuIndex);
    }

    private void ActivateMenuItem(int index)
    {
        switch (index)
        {
            case 0: _placeholderTitleKey = "GarageTitle"; SetState(FlowState.Placeholder); break;
            case 1: _placeholderTitleKey = "RaceTitle"; SetState(FlowState.Placeholder); break;
            case 2: _placeholderTitleKey = "EventsTitle"; SetState(FlowState.Placeholder); break;
            case 3: _optionsIndex = 0; SetState(FlowState.Options); break;
            case 4: Exit(); break;
        }
    }

    private void CycleLanguage(int direction)
    {
        int next = ((int)_localization.Override + direction + 3) % 3;
        _localization.SetOverride((LanguageOverride)next);
    }

    private void UpdateOptions(Func<Keys, bool> pressed, MouseState mouse, Func<bool> clicked)
    {
        if (pressed(Keys.Down) || pressed(Keys.S))
            _optionsIndex = (_optionsIndex + 1) % 2;
        if (pressed(Keys.Up) || pressed(Keys.W))
            _optionsIndex = (_optionsIndex + 1) % 2;
        if (_optionsIndex == 0)
        {
            // Arrows only here: D is the test-scene Drift shortcut and
            // must stay inert in the normal flow.
            if (pressed(Keys.Right))
                CycleLanguage(1);
            if (pressed(Keys.Left))
                CycleLanguage(-1);
            if (pressed(Keys.Enter) || pressed(Keys.Space))
                CycleLanguage(1);
        }
        else if (pressed(Keys.Enter) || pressed(Keys.Space))
        {
            SetState(FlowState.MainMenu);
        }
        for (int i = 0; i < _optionsRects.Count && i < 2; i++)
        {
            if (_optionsRects[i].Contains(mouse.Position))
            {
                _optionsIndex = i;
                if (clicked())
                {
                    if (i == 0) CycleLanguage(1);
                    else SetState(FlowState.MainMenu);
                }
            }
        }
        if (pressed(Keys.Escape))
            SetState(FlowState.MainMenu);
    }

    private void UpdateTestScene(KeyboardState keyboard, Func<Keys, bool> Pressed, float elapsed)
    {
        // Origin gate: shell/profile switching (and every other test
        // shortcut) only ever runs in the test scene.
        if (!GameFlowGate.TestSceneShortcutsEnabled(_state))
            return;
#if !IOS && !ANDROID && !MONORC_WEB
        if (GamePad.GetState(PlayerIndex.One).Buttons.Back == ButtonState.Pressed || keyboard.IsKeyDown(Keys.Escape))
            Exit();
#endif
        if (Pressed(Keys.Space)) _preview.Paused = !_preview.Paused;
        if (Pressed(Keys.C)) _preview.NextCamera();
        if (Pressed(Keys.R)) _preview.Reset();
        if (Pressed(Keys.Tab)) _preview.ToggleCar();
        if (Pressed(Keys.B)) _preview.ToggleShell();
        if (Pressed(Keys.O)) _preview.SelectDriveProfile(false);
        if (Pressed(Keys.D)) _preview.SelectDriveProfile(true);
        bool Down(Keys a, Keys b) => keyboard.IsKeyDown(a) || keyboard.IsKeyDown(b);
        float acceleration = Down(Keys.W, Keys.Up) ? 1 : 0;
        float brake = Down(Keys.S, Keys.Down) ? 1 : 0;
        float reverse = keyboard.IsKeyDown(Keys.X) ? 1 : 0;
        float steering = (Down(Keys.Left, Keys.A) ? 1 : 0) - (keyboard.IsKeyDown(Keys.Right) ? 1 : 0);
        if (!string.IsNullOrEmpty(_driftCaptureDirectory))
        {
            _driftCaptureTime += elapsed;
            acceleration = 1;
            steering = _driftCaptureTime < 4f ? 1 : 0;
            if (_driftCaptureTime >= _driftCaptureShot * 0.5f)
                _driftCaptureDue = true;
            if (_driftCaptureTime > 5.2f)
                Exit();
        }
        if (!string.IsNullOrEmpty(_shellCaptureDirectory)
            || !string.IsNullOrEmpty(_wheelCaptureDirectory))
        {
            acceleration = brake = reverse = steering = 0;
        }
        _preview.SetDriveInput(acceleration, brake, reverse, steering);
        _preview.Update(elapsed);
#if !ANDROID && !IOS && !MONORC_WEB
        Window.Title = $"MonoRC | {_preview.ControlledCar} | {_preview.DriveMode} | {_preview.SpeedKph:0.0}/{_preview.MaximumSpeedKph:0.0} km/h | {_preview.ShotName} | {(_preview.Paused ? "Pausa" : "Preview")} | {_preview.SurfaceName} | W/↑: acelera · S/↓/X: freia/ré · ←/→: direção · Tab: trocar carro · B: shell " + _preview.ShellName + " · O: Onroad · D: Drift · Espaço: pausa · C: câmera · R: reiniciar";
#endif
    }

    // ---- deterministic flow capture (validation only) ----
    private void SetFlowCaptureShot(int shot)
    {
        _flowCaptureShot = shot;
        switch (shot)
        {
            case 0:
                _localization.SetOverride(LanguageOverride.PortugueseBrazil);
                SetState(FlowState.SplashMonoGame); _stateTime = 0.8f;
                break;
            case 1: SetState(FlowState.Title); _stateTime = 0.9f; break;
            case 2:
                SetState(FlowState.Intro);
                for (int i = 0; i < 90; i++)
                    _preview.Update(1f / 60f * IntroTimeScale);
                _stateTime = 2.2f;
                break;
            case 3:
                _localization.SetOverride(LanguageOverride.PortugueseBrazil);
                SetState(FlowState.MainMenu);
                break;
            case 4:
                _localization.SetOverride(LanguageOverride.English);
                SetState(FlowState.MainMenu);
                break;
            case 5:
                _localization.SetOverride(LanguageOverride.PortugueseBrazil);
                _optionsIndex = 0;
                SetState(FlowState.Options);
                break;
        }
    }

    private void SaveCaptureFrame(string directory, string name)
    {
        Directory.CreateDirectory(directory);
        int width = GraphicsDevice.PresentationParameters.BackBufferWidth;
        int height = GraphicsDevice.PresentationParameters.BackBufferHeight;
        var pixels = new Color[width * height];
        GraphicsDevice.GetBackBufferData(pixels);
        using var image = new Texture2D(GraphicsDevice, width, height);
        image.SetData(pixels);
        using var file = File.Create(Path.Combine(directory, name));
        image.SaveAsPng(file, width, height);
    }

    protected override void Draw(GameTime gameTime)
    {
        switch (_state)
        {
            case FlowState.Test:
                _preview.Draw();
                break;
            case FlowState.Intro:
            case FlowState.MainMenu:
            case FlowState.Options:
            case FlowState.Placeholder:
                _preview.Draw();
                DrawOverlay();
                break;
            default:
                // The classic MonoGame splash ships on a white background.
                GraphicsDevice.Clear(_state == FlowState.SplashMonoGame
                    ? Color.White
                    : new Color(10, 12, 18));
                DrawOverlay();
                break;
        }

        if (!string.IsNullOrEmpty(_flowCaptureDirectory))
        {
            _flowCaptureFrame++;
            if (_flowCaptureFrame % 3 == 0)
            {
                SaveCaptureFrame(_flowCaptureDirectory,
                    $"flow-{_flowCaptureShot:00}.png");
                if (_flowCaptureShot >= 5) Exit();
                else SetFlowCaptureShot(_flowCaptureShot + 1);
            }
        }
        if (!string.IsNullOrEmpty(_driftCaptureDirectory) && _driftCaptureDue)
        {
            _driftCaptureDue = false;
            SaveCaptureFrame(_driftCaptureDirectory, $"drift-{_driftCaptureShot:00}.png");
            _driftCaptureShot++;
        }
        if (!string.IsNullOrEmpty(_shellCaptureDirectory))
        {
            _shellCaptureFrame++;
            if (_shellCaptureFrame % 2 == 0)
            {
                int shot = _shellCaptureFrame / 2 - 1;
                SaveCaptureFrame(_shellCaptureDirectory, $"shell-{shot:00}.png");
                File.AppendAllText(Path.Combine(
                    _shellCaptureDirectory, "shell-capture.log"),
                    $"shot={shot} shell={_preview.ShellName} " +
                    $"index={_preview.ShellIndex}/{_preview.ShellCount}\n");
                if (shot >= _preview.ShellCaptureShotCount - 1) Exit();
                else _preview.SetShellCaptureShot(shot + 1);
            }
        }
        if (!string.IsNullOrEmpty(_wheelCaptureDirectory))
        {
            _wheelCaptureFrame++;
            if (_wheelCaptureFrame % 2 == 0)
            {
                int shot = _wheelCaptureFrame / 2 - 1;
                SaveCaptureFrame(_wheelCaptureDirectory, $"wheel-{shot:00}.png");
                File.AppendAllText(Path.Combine(
                    _wheelCaptureDirectory, "wheel-capture.log"),
                    $"shot={shot} car={_preview.ControlledCar} shell={_preview.ShellName} " +
                    $"playerSteer={_preview.ControlledPlayerSteeringDegrees:0.0}deg " +
                    $"gyro={_preview.ControlledGyroCorrectionDegrees:0.0}deg " +
                    $"effectiveSteer={_preview.ControlledSteeringDegrees:0.0}deg\n");
                if (shot >= 9) Exit();
                else _preview.SetWheelCaptureShot(shot + 1);
            }
        }
        if (!string.IsNullOrEmpty(_captureDirectory))
        {
            _captureFrame++;
            if (_captureFrame % 2 == 0)
            {
                SaveCaptureFrame(_captureDirectory, $"camera-{_captureFrame / 2 - 1}.png");
                if (_captureFrame >= 12) Exit();
                else _preview.NextCamera();
            }
        }
        base.Draw(gameTime);
    }

    // ---- overlay drawing (splash / title / intro / menu / options) ----
    private string Sanitize(SpriteFont font, string text)
    {
        var chars = new HashSet<char>(font.Characters);
        var result = new char[text.Length];
        for (int i = 0; i < text.Length; i++)
            result[i] = chars.Contains(text[i]) ? text[i] : ' ';
        return new string(result);
    }

    private void DrawCentered(SpriteFont font, string text, float centerX,
        float y, Color color, float maxWidth = 0)
    {
        text = Sanitize(font, text);
        Vector2 size = font.MeasureString(text);
        float scale = maxWidth > 0 && size.X > maxWidth ? maxWidth / size.X : 1f;
        _spriteBatch.DrawString(font, text,
            new Vector2(centerX - size.X * scale / 2f, y),
            color, 0f, Vector2.Zero, scale, SpriteEffects.None, 0f);
    }

    private void DrawRect(Rectangle rect, Color color) =>
        _spriteBatch.Draw(_pixel, rect, color);

    private void DrawOverlay()
    {
        var viewport = GraphicsDevice.Viewport;
        int w = viewport.Width, h = viewport.Height;
        _spriteBatch.Begin(SpriteSortMode.Deferred, BlendState.AlphaBlend);

        switch (_state)
        {
            case FlowState.SplashMonoGame:
            {
                // Classic official MonoGame splash image, shown as-is
                // (no custom text or mark over it), fitted inside the
                // viewport on its own white background.
                float scale = Math.Min((float)w / _monoGameSplash.Width,
                    (float)h / _monoGameSplash.Height);
                int sw = (int)(_monoGameSplash.Width * scale);
                int sh = (int)(_monoGameSplash.Height * scale);
                _spriteBatch.Draw(_monoGameSplash,
                    new Rectangle((w - sw) / 2, (h - sh) / 2, sw, sh),
                    Color.White);
                break;
            }
            case FlowState.Title:
            {
                float fade = MathHelper.Clamp(_stateTime / 0.6f, 0, 1);
                DrawRect(new Rectangle(0, h / 2 - 150, w, 300),
                    new Color(16, 20, 30) * fade);
                DrawRect(new Rectangle(0, h / 2 + 132, w, 6),
                    new Color(245, 124, 0) * fade);
                DrawCentered(_titleFont, L("GameTitle"), w / 2f, h / 2f - 110,
                    Color.White * fade, w * 0.92f);
                DrawCentered(_menuFontClean, L("GameTagline"), w / 2f, h / 2f + 60,
                    new Color(255, 183, 77) * fade, w * 0.85f);
                break;
            }
            case FlowState.Intro:
            {
                // Letterbox bars + huge scratched title over the drift.
                int bar = (int)(h * 0.11f);
                DrawRect(new Rectangle(0, 0, w, bar), Color.Black * 0.85f);
                DrawRect(new Rectangle(0, h - bar, w, bar), Color.Black * 0.85f);
                float t = MathHelper.Clamp((_stateTime - 0.4f) / 1.2f, 0, 1);
                float scalePulse = 0.92f + 0.08f * t;
                string title = Sanitize(_titleFont, L("GameTitle"));
                Vector2 size = _titleFont.MeasureString(title);
                float scale = Math.Min(w * 0.94f / size.X, 1.6f) * scalePulse;
                _spriteBatch.DrawString(_titleFont, title,
                    new Vector2(w / 2f - size.X * scale / 2f + 4,
                        h * 0.50f + 4),
                    Color.Black * (0.75f * t), 0f, Vector2.Zero, scale,
                    SpriteEffects.None, 0f);
                _spriteBatch.DrawString(_titleFont, title,
                    new Vector2(w / 2f - size.X * scale / 2f, h * 0.50f),
                    Color.White * t, 0f, Vector2.Zero, scale,
                    SpriteEffects.None, 0f);
                DrawCentered(_menuFontClean, L("SkipHint"), w / 2f, h - bar + 12,
                    Color.LightGray * 0.9f, w * 0.55f);
                break;
            }
            case FlowState.MainMenu:
            {
                DrawRect(new Rectangle(0, 0, w, h), Color.Black * 0.45f);
                DrawCentered(_titleFont, L("GameTitle"), w / 2f, h * 0.06f,
                    Color.White, w * 0.8f);
                _menuRects.Clear();
                float itemHeight = Math.Max(52f, h * 0.085f);
                float startY = h * 0.38f;
                for (int i = 0; i < MenuKeys.Length; i++)
                {
                    var rect = new Rectangle((int)(w * 0.32f),
                        (int)(startY + i * itemHeight), (int)(w * 0.36f),
                        (int)(itemHeight - 8));
                    _menuRects.Add(rect);
                    bool selected = i == _menuIndex;
                    if (selected)
                    {
                        DrawRect(rect, new Color(245, 124, 0) * 0.92f);
                        DrawRect(new Rectangle(rect.X - 18, rect.Y, 8, rect.Height),
                            Color.White);
                    }
                    else
                    {
                        DrawRect(rect, Color.Black * 0.35f);
                    }
                    DrawCentered(_menuFontClean, L(MenuKeys[i]), w / 2f,
                        rect.Y + 2, selected ? Color.Black : Color.White,
                        rect.Width * 0.885f);
                }
                DrawCentered(_menuFontClean, L("MenuHint"), w / 2f, h * 0.885f,
                    Color.LightGray, w * 0.85f);
                break;
            }
            case FlowState.Options:
            {
                DrawRect(new Rectangle(0, 0, w, h), Color.Black * 0.55f);
                DrawCentered(_titleFont, L("OptionsTitle"), w / 2f, h * 0.08f,
                    Color.White, w * 0.8f);
                string languageValue = _localization.Override switch
                {
                    LanguageOverride.English => L("LanguageEnglish"),
                    LanguageOverride.PortugueseBrazil => L("LanguagePortuguese"),
                    _ => L("LanguageAuto"),
                };
                string[] rows =
                {
                    L("OptionLanguage") + "  " + languageValue,
                    L("OptionBack"),
                };
                _optionsRects.Clear();
                float itemHeight = Math.Max(56f, h * 0.09f);
                float startY = h * 0.40f;
                for (int i = 0; i < rows.Length; i++)
                {
                    var rect = new Rectangle((int)(w * 0.24f),
                        (int)(startY + i * itemHeight), (int)(w * 0.52f),
                        (int)(itemHeight - 8));
                    _optionsRects.Add(rect);
                    bool selected = i == _optionsIndex;
                    DrawRect(rect, selected
                        ? new Color(245, 124, 0) * 0.92f
                        : Color.Black * 0.35f);
                    DrawCentered(_menuFontClean, rows[i], w / 2f, rect.Y + 2,
                        selected ? Color.Black : Color.White, rect.Width * 0.94f);
                }
                DrawCentered(_menuFontClean, L("OptionsHint"), w / 2f, h * 0.885f,
                    Color.LightGray, w * 0.9f);
                break;
            }
            case FlowState.Placeholder:
            {
                DrawRect(new Rectangle(0, 0, w, h), Color.Black * 0.55f);
                DrawCentered(_titleFont, L(_placeholderTitleKey), w / 2f, h * 0.14f,
                    Color.White, w * 0.85f);
                DrawCentered(_menuFontClean, L("ComingSoon"), w / 2f, h * 0.46f,
                    new Color(255, 183, 77), w * 0.85f);
                DrawCentered(_menuFontClean, L("PlaceholderBody"), w / 2f, h * 0.58f,
                    Color.White, w * 0.85f);
                DrawCentered(_menuFontClean, L("BackHint"), w / 2f, h * 0.885f,
                    Color.LightGray, w * 0.85f);
                break;
            }
        }
        _spriteBatch.End();
    }

    protected override void UnloadContent()
    {
        _preview?.Dispose();
        _spriteBatch?.Dispose();
        _pixel?.Dispose();
        _monoGameSplash?.Dispose();
        base.UnloadContent();
    }
}
