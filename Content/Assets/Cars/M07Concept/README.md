# Tamiya M-07 Concept (M07Concept)

Asset gerado pelo pipeline completo das skills do repo a partir do export
em `/Users/weslley/Cars/Tamiya M-07 Concept` (geração com template
RC_1_10, imagem única Hi3D 1536), sem alterar a fonte.

## Pipeline percorrido
Validação de inputs → split por componentes conectados (rodas por
envelope; Motor/ESC/Receiver/Servo/Battery por região, estágio
genérico `internal_parts` do classify/assemble) → animação das rodas
(Forward/Reverse/StationarySteering 1-121) → escala pelo entre-eixos
225 mm (M) → cleanup de resíduo de pneu (agnóstico) → QA
`validate_rc_wheels` PASS → export MRC1 + atlas → colisão cápsula →
registro no Content Builder. Cena de teste com 3 carros (TT02,
FlyingFish, M07Concept), Tab cicla o controlado.

Números: fonte 13,87M polígonos, 11.200 ilhas; separados
Chassis_Integrated 8,63M, rodas ~0,83-1,01M cada (reconstruídas),
Motor 898k, Battery 299k, Servo 103k, ESC 97k, Receiver 68k faces;
cleanup removeu 6.424 faces; escala 1,490; colisão raio 0,085 m.

## Stock (58647)
Kit de chassi FWD front-midship, monocoque, 332x164 mm, entre-eixos
225/239 mm (225 usado), diferencial de engrenagens, double wishbone,
CVA, relação 5.78:1 com pinhão 20T incluso. Motor/pneus/ESC/radio/
bateria são vendidos à parte: manifesto registra setup equivalente
instalado na simulação (Torque Tuned 540, TBLE-02S, pneus 60D,
bateria stick), velocidade teórica ~31,3 km/h (estimativa).

## Drift com gyro
Perfil Drift com gyro heading-hold (gain 1.0, correção máx. 22 graus,
FWD pede mais correção) e pneus drift duros (grip 0.95 frente /
0.32 traseira): traseira desliza, gyro contra-esterça as rodas
dianteiras no sentido contrário ao slip para manter o heading.
Onroad sem gyro. Ver skill `monogame-rc-car`.
