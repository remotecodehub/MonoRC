# Drift Race Track — preview RC

A cena usa metros: a geometria de DriftTrack3.blend foi multiplicada por 0,1.
A pista ocupa aproximadamente 31 × 38 m; o terreno e a vegetação estendem a área.
A origem e a orientação seguem a conversão Blender Z-up para MonoGame Y-up.

- `Source/`: arquivo Blender e texturas de origem; road.json contém a topologia
  usada para gerar o percurso.
- `Runtime/`: malhas estáticas MRC1, texturas e percurso fechado em metros.
- O percurso é uma linha de demonstração sobre o asfalto, sem física ou colisão.

## Executar

Na raiz do projeto:

```sh
dotnet run --project Platforms/DesktopGL
```

Espaço pausa/continua; C alterna a câmera; R reinicia o percurso; Esc fecha.
As câmeras também alternam automaticamente a cada nove segundos.

## Regenerar os dados

O exportador requer Blender; o preparo de dados requer Python com numpy, scipy
e Pillow. Execute na raiz, substituindo `blender` pelo executável instalado:

```sh
blender -b Content/Assets/Tracks/drift-race-track/Source/DriftTrack3.blend \
  -P Tools/AssetPipeline/export_track.py -- "$PWD/Content/Assets/Tracks/drift-race-track/Runtime"
python3 Tools/AssetPipeline/prepare_track_data.py
python3 Tools/AssetPipeline/convert_car.py
```

O carro vem do GLB já presente em `Content/Assets/Cars/HSP Unlimited Fliying
Fish 94123/`. A conversão normaliza o comprimento para 0,45 m e reduz a malha
por agrupamento espacial, preservando as ilhas UV. A origem do modelo fica no
centro da base, com frente em +Z. É uma representação estática para o preview.

MRC1: cabeçalho ASCII de 4 bytes, contagens uint32 little-endian de vértices e
índices, vértices float32 (posição XYZ, normal XYZ, UV), índices uint32.
O Content Builder copia essas malhas e o JSON e compila as texturas para XNB.
