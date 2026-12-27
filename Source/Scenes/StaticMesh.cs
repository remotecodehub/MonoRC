using System;
using System.IO;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;

namespace MonoRC.Scenes;

/// <summary>Static geometry produced by Tools/AssetPipeline (MRC1).</summary>
internal sealed class StaticMesh : IDisposable
{
    private readonly VertexBuffer _vertices;
    private readonly IndexBuffer _indices;
    private readonly int _triangles;

    public StaticMesh(GraphicsDevice device, string path)
    {
        using var stream = TitleContainer.OpenStream("Content/" + path);
        using var reader = new BinaryReader(stream);
        if (reader.ReadUInt32() != 0x3143524d)
            throw new InvalidDataException("Invalid MonoRC mesh: " + path);
        int vertexCount = checked((int)reader.ReadUInt32());
        int indexCount = checked((int)reader.ReadUInt32());
        var vertices = new VertexPositionNormalTexture[vertexCount];
        for (int i = 0; i < vertexCount; i++)
        {
            var position = new Vector3(reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle());
            var normal = new Vector3(reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle());
            var uv = new Vector2(reader.ReadSingle(), reader.ReadSingle());
            vertices[i] = new VertexPositionNormalTexture(position, normal, uv);
        }
        var indices = new int[indexCount];
        for (int i = 0; i < indexCount; i++)
            indices[i] = checked((int)reader.ReadUInt32());

        _vertices = new VertexBuffer(device, VertexPositionNormalTexture.VertexDeclaration,
            vertexCount, BufferUsage.WriteOnly);
        _vertices.SetData(vertices);
        _indices = new IndexBuffer(device, IndexElementSize.ThirtyTwoBits, indexCount, BufferUsage.WriteOnly);
        _indices.SetData(indices);
        _triangles = indexCount / 3;
    }

    public void Draw(GraphicsDevice device)
    {
        device.SetVertexBuffer(_vertices);
        device.Indices = _indices;
        device.DrawIndexedPrimitives(PrimitiveType.TriangleList, 0, 0, _triangles);
    }

    public void Dispose()
    {
        _vertices.Dispose();
        _indices.Dispose();
    }
}
