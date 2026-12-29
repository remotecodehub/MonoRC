# Drift Race Track — preview RC

A cena usa metros: os meshes da pista foram exportados com escala 0,1 e eixo
Blender Z-up convertido para MonoGame Y-up. O TT02 percorre uma rota de 118 m.

- `Source/`: fonte Blender, topologia da pista, controles e exclusões da rota.
- `Runtime/`: meshes MRC1, texturas, `collision.mesh`, `surfaces.json` e rota.
- `collision.mesh` contém trilhos, barreiras, postes/barreiras cilíndricas, cones,
  bandeiras e placas. A consulta espacial usa triângulos e considera o volume do
  carro, permitindo colisão no preview sem fechar o interior das curvas.
- `surfaces.json` define grip: asfalto 1,0, terra 0,58 e grama 0,42. A pista
  fornecida marca asfalto e terreno gramado; não tem uma região de terra separada.
  Os coeficientes de terra já estão prontos para meshes que recebam esse rótulo.
- A física projeta a gravidade sobre a normal da superfície e modifica
  aceleração, frenagem, arrasto e grip lateral ao cruzar materiais.
  **A geometria atual é plana**, portanto o efeito de subidas/descidas só fica
  visível quando uma pista exportada contém inclinação real.


## Executar

Na raiz do projeto:

```sh
dotnet run --project Platforms/DesktopGL
```

Espaço pausa/continua; C alterna a câmera; R reinicia o percurso; Esc fecha.
As câmeras alternam a cada nove segundos durante o percurso automático. Ao dirigir, C alterna somente entre Follow Person e First Person; após 10 segundos sem comandos, o percurso automático volta.

## Regenerar os dados

O exportador requer a fonte Blender materializada. Se o checkout mantiver o
ponteiro LFS no projeto, use o `.blend` original em `RCTRACKS/drift-race-track-free`.
O preparo requer Python com numpy, scipy e Pillow:

```sh
blender -b /path/to/DriftTrack3.blend \
  -P .agents/skills/monogame-rc-track/scripts/export_track.py -- \
  "$PWD/Content/Assets/Tracks/drift-race-track/Runtime"
uv run --no-project --with numpy --with scipy --with pillow python \
  .agents/skills/monogame-rc-track/scripts/prepare_track_data.py --track \
  Content/Assets/Tracks/drift-race-track
```

A prévia usa o TT02 animado, registrado pelo Content Builder.

MRC1: cabeçalho ASCII de 4 bytes, contagens uint32 little-endian de vértices e
índices, vértices float32 (posição XYZ, normal XYZ, UV), índices uint32.
O Content Builder copia essas malhas e o JSON e compila as texturas para XNB.
