using System;
using System.IO;
using System.Text.Json;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Content;
using Microsoft.Xna.Framework.Graphics;

namespace MonoRC.Scenes;

internal sealed class TrackPreviewScene : IDisposable
{
    private const string Track = "Tracks/drift-race-track/Runtime/";
    private static readonly string[] Layers = { "ground", "asphalt", "metal", "decals", "foliage" };
    private readonly GraphicsDevice _device;
    private readonly StaticMesh[] _meshes = new StaticMesh[Layers.Length];
    private readonly Texture2D[] _textures = new Texture2D[Layers.Length];
    private readonly BasicEffect _lit;
    private readonly AlphaTestEffect _cutout;
    private readonly StaticMesh _car;
    private readonly Texture2D _carTexture;
    private readonly Vector3[] _route;
    private readonly float[] _distance;
    private readonly float _length;
    private float _travel, _clock, _shotTime;
    private int _shot;
    private Vector3 _carPosition, _cameraPosition, _cameraTarget;
    private float _yaw;
    public bool Paused { get; set; }
    public string ShotName => new[] { "Aérea", "Acompanhamento", "Curva", "Panorâmica" }[_shot];

    public TrackPreviewScene(GraphicsDevice device, ContentManager content)
    {
        _device = device;
        for (int i = 0; i < Layers.Length; i++)
        {
            _meshes[i] = new StaticMesh(device, Track + Layers[i] + ".mesh");
            _textures[i] = content.Load<Texture2D>(Track + Layers[i]);
        }
        _car = new StaticMesh(device, "Cars/FlyingFish/Runtime/car.mesh");
        _carTexture = content.Load<Texture2D>("Cars/FlyingFish/Runtime/car");
        using (var stream = TitleContainer.OpenStream("Content/" + Track + "route.json"))
            _route = JsonSerializer.Deserialize<float[][]>(stream) is { } points
                ? Array.ConvertAll(points, p => new Vector3(p[0], p[1], p[2]))
                : throw new InvalidDataException("Missing preview route");
        _distance = new float[_route.Length + 1];
        for (int i = 0; i < _route.Length; i++)
            _distance[i + 1] = _distance[i] + Vector3.Distance(_route[i], _route[(i + 1) % _route.Length]);
        _length = _distance[^1];

        _lit = new BasicEffect(device)
        {
            TextureEnabled = true,
            LightingEnabled = true,
            AmbientLightColor = new Vector3(0.52f),
            SpecularColor = new Vector3(0.08f),
            SpecularPower = 16
        };
        _lit.DirectionalLight0.Enabled = true;
        _lit.DirectionalLight0.Direction = Vector3.Normalize(new Vector3(-0.5f, -1f, 0.35f));
        _lit.DirectionalLight0.DiffuseColor = new Vector3(0.65f, 0.62f, 0.57f);
        _cutout = new AlphaTestEffect(device)
        {
            AlphaFunction = CompareFunction.Greater,
            ReferenceAlpha = 90
        };
        UpdatePose(0, true);
    }

    private Vector3 Sample(float distance)
    {
        distance = ((distance % _length) + _length) % _length;
        int i = Array.BinarySearch(_distance, distance);
        if (i < 0) i = ~i - 1;
        i = Math.Clamp(i, 0, _route.Length - 1);
        float span = _distance[i + 1] - _distance[i];
        float t = span > 0.00001f ? (distance - _distance[i]) / span : 0;
        return Vector3.Lerp(_route[i], _route[(i + 1) % _route.Length], t);
    }

    public void Reset()
    {
        _travel = _clock = _shotTime = 0;
        _shot = 0;
        UpdatePose(0, true);
    }

    public void NextCamera()
    {
        _shot = (_shot + 1) % 4;
        _shotTime = 0;
    }

    public void Update(float elapsed)
    {
        if (Paused) return;
        elapsed = Math.Clamp(elapsed, 0, 0.1f);
        _travel = (_travel + elapsed * 2.5f) % _length;
        _clock += elapsed;
        _shotTime += elapsed;
        if (_shotTime >= 9) NextCamera();
        UpdatePose(elapsed, false);
    }

    private void UpdatePose(float elapsed, bool snap)
    {
        _carPosition = Sample(_travel);
        var forward = Vector3.Normalize(Sample(_travel + 0.18f) - Sample(_travel - 0.18f));
        _yaw = MathF.Atan2(forward.X, forward.Z);
        var right = Vector3.Normalize(Vector3.Cross(Vector3.Up, forward));
        var ahead = Sample(_travel + 0.55f);
        Vector3 position, target;
        switch (_shot)
        {
            case 0:
                // Slowly orbit above the car and the surrounding bends.
                float angle = _clock * 0.32f;
                position = _carPosition + new Vector3(5 * MathF.Cos(angle), 8, 5 * MathF.Sin(angle));
                target = Vector3.Lerp(_carPosition, ahead, 0.5f);
                break;
            case 1:
                position = _carPosition - forward * 1.15f + right * 0.45f + Vector3.Up * 0.72f;
                target = ahead + Vector3.Up * 0.12f;
                break;
            case 2:
                // A drifting roadside view, looking toward the moving car.
                position = Sample(_travel + 1.5f) + right * (2.1f + 0.3f * MathF.Sin(_clock));
                position.Y = 1.5f;
                target = _carPosition + Vector3.Up * 0.12f;
                break;
            default:
                position = _carPosition + new Vector3(8 * MathF.Cos(_clock * 0.18f), 12, 8 * MathF.Sin(_clock * 0.18f));
                target = _carPosition;
                break;
        }
        float blend = snap ? 1 : 1 - MathF.Exp(-3.5f * elapsed);
        _cameraPosition = Vector3.Lerp(_cameraPosition, position, blend);
        _cameraTarget = Vector3.Lerp(_cameraTarget, target, blend);
    }

    public void Draw()
    {
        _device.Clear(new Color(153, 193, 222));
        _device.DepthStencilState = DepthStencilState.Default;
        _device.RasterizerState = RasterizerState.CullNone;
        _device.BlendState = BlendState.Opaque;
        _device.SamplerStates[0] = SamplerState.LinearWrap;
        var view = Matrix.CreateLookAt(_cameraPosition, _cameraTarget, Vector3.Up);
        var projection = Matrix.CreatePerspectiveFieldOfView(MathHelper.ToRadians(48),
            _device.Viewport.AspectRatio, 0.025f, 100f);
        _lit.View = _cutout.View = view;
        _lit.Projection = _cutout.Projection = projection;
        for (int i = 0; i < Layers.Length; i++)
        {
            if (i >= 3)
            {
                _cutout.World = Matrix.Identity;
                _cutout.Texture = _textures[i];
                foreach (var pass in _cutout.CurrentTechnique.Passes)
                {
                    pass.Apply();
                    _meshes[i].Draw(_device);
                }
            }
            else
            {
                _lit.World = Matrix.Identity;
                _lit.Texture = _textures[i];
                _lit.DiffuseColor = i == 2 ? new Vector3(0.55f) : Vector3.One;
                foreach (var pass in _lit.CurrentTechnique.Passes)
                {
                    pass.Apply();
                    _meshes[i].Draw(_device);
                }
            }
        }
        _lit.World = Matrix.CreateRotationY(_yaw) * Matrix.CreateTranslation(_carPosition + Vector3.Up * 0.005f);
        _lit.Texture = _carTexture;
        _lit.DiffuseColor = Vector3.One;
        foreach (var pass in _lit.CurrentTechnique.Passes)
        {
            pass.Apply();
            _car.Draw(_device);
        }
    }

    public void Dispose()
    {
        foreach (var mesh in _meshes) mesh.Dispose();
        _car.Dispose();
        _lit.Dispose();
        _cutout.Dispose();
    }
}
