using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Microsoft.Xna.Framework.Input;
using MonoRC.Scenes;

namespace MonoRC;

public class MonoRCGame : Game
{
    private readonly GraphicsDeviceManager _graphics;
    private TrackPreviewScene _preview;
    private KeyboardState _previous;

    public MonoRCGame()
    {
        _graphics = new GraphicsDeviceManager(this)
        {
            GraphicsProfile = GraphicsProfile.HiDef,
            PreferredBackBufferWidth = 1280,
            PreferredBackBufferHeight = 720,
            PreferMultiSampling = true
        };
        Content.RootDirectory = "Content";
        IsMouseVisible = true;
        Window.AllowUserResizing = true;
    }

    protected override void LoadContent()
    {
        _preview = new TrackPreviewScene(GraphicsDevice, Content);
    }

    protected override void Update(GameTime gameTime)
    {
        var keyboard = Keyboard.GetState();
        if (GamePad.GetState(PlayerIndex.One).Buttons.Back == ButtonState.Pressed || keyboard.IsKeyDown(Keys.Escape))
            Exit();
        bool Pressed(Keys key) => keyboard.IsKeyDown(key) && _previous.IsKeyUp(key);
        if (Pressed(Keys.Space)) _preview.Paused = !_preview.Paused;
        if (Pressed(Keys.C)) _preview.NextCamera();
        if (Pressed(Keys.R)) _preview.Reset();
        _preview.Update((float)gameTime.ElapsedGameTime.TotalSeconds);
        Window.Title = $"MonoRC | Drift Race Track | {_preview.ShotName} | {(_preview.Paused ? "Pausa" : "Preview")} | Espaço: pausa · C: câmera · R: reiniciar";
        _previous = keyboard;
        base.Update(gameTime);
    }

    protected override void Draw(GameTime gameTime)
    {
        _preview.Draw();
        base.Draw(gameTime);
    }

    protected override void UnloadContent()
    {
        _preview?.Dispose();
        base.UnloadContent();
    }
}
