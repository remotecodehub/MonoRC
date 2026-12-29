using System;
using System.IO;
using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;

namespace MonoRC.Scenes;

/// <summary>Static geometry produced by MonoGame RC skills (MRC1).</summary>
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
            Math.Max(1, vertexCount), BufferUsage.WriteOnly);
        if (vertexCount > 0) _vertices.SetData(vertices);
        _indices = new IndexBuffer(device, IndexElementSize.ThirtyTwoBits,
            Math.Max(1, indexCount), BufferUsage.WriteOnly);
        if (indexCount > 0) _indices.SetData(indices);
        _triangles = indexCount / 3;
    }

    public void Draw(GraphicsDevice device)
    {
        if (_triangles == 0) return;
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
