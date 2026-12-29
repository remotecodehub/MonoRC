# Kyosho FAZER Mk2 FZ02 (KyoshoFazerMk2Fz02)

Asset gerado pelo pipeline completo das skills do repo a partir do export
em `/Users/weslley/Cars/Kyosho FAZER Mk2 FZ02/Kyosho-FAZER-Mk2-FZ02-v4-LODs-game-fe4072e3`
(template RC_1_10), sem alterar a fonte. Chassi aberto, sem carroceria
(a shell pintada do Readyset nao esta no asset e nenhuma shell e
referenciada neste manifesto; o catalogo de shells e externo ao carro).

## Pipeline percorrido
Staging: bake do mundo, rotacao -90 graus em Z (frente do para-choque de
espuma, que estava em -X, vai para +Y; bateria longitudinal em -Y vai
para a esquerda -X) e escala lateral x por 200/216,8 = 0,9225 para a
largura stock exata de 200 mm (comprimento/altura/entre-eixos intactos:
375,9 x 110 mm, entre-eixos 260 mm). Depois: validacao de inputs ->
split por componentes conectados (rodas por envelope, reconstruidas
concentricamente com 15 raios; Battery/Motor/ESC/Receiver/Servo por
regiao) -> animacao das rodas -> escala pelo entre-eixos 260 mm
(fator 1,0) -> cleanup de residuo de pneu (agnostico) -> QA
`validate_rc_wheels` PASS -> export MRC1 + atlas -> colisao capsula ->
registro no Content Builder. Cena de teste com 4 carros (TT02,
FlyingFish, M07Concept, KyoshoFazerMk2Fz02), Tab cicla o controlado.

Numeros: fonte 14.556.533 poligonos, 118.892 ilhas; separados
Chassis_Integrated 8.771.728, Battery 1.519.615, Motor 763.674,
ESC 218.591, Receiver 52.665, Servo 131.900 faces (rodas da fonte
~0,75-0,79M cada, reconstruidas); cleanup removeu 396.149 faces
(raio adotado 0,04006 m; dry-run posterior 0); colisao capsula raio
0,0965 m, altura 0,110 m.

## Stock (Readyset RTR)
1:10 shaft full-time 4WD, chassi nylon sem upper deck com gearbox
integrado, 375x200x110 mm, entre-eixos 260 mm, tread 174 mm F/R,
pneus 66x25 mm em rodas pretas de 15 raios, hex 12 mm, hubs estilo
brake-disc offset 0/+5 mm, diferenciais bevel gear com graxa F/R,
slipper clutch, full ball bearings, amortecedores a oleo
reconstruiveis, double wishbone independente, ground clearance
~8 mm, peso ~1650 g com carroceria, relacao 6,54:1 (pinhao 32T
48dp/0,5mod, spur 68T; pinhoes 29-37T suportados). Motor Kyosho G14L
550 14T brushed (long-can, anel de torque de aco, ventoinha interna),
ESC SPEED HOUSE KA060-91W 60A waterproof (FWD/brake/REV, NiMH
7,2-8,4V / LiPo 2S, Super Plug), servo KS202W waterproof
(3,0 kg-cm, 0,25 s/60 graus, spline 25T), radio Syncro KT-231P+ com
receiver KR-331 (3 canais, FHSS, failsafe). Bateria, carregador e
4xAA do transmissor NAO incluidos (recomendada NiMH 7,2V SPEED HOUSE
71322/71324 ou LiPo 2S); a peca Battery separada na geometria e
registrada como required-not-included. Velocidade teorica sem carga
10,57 m/s = 38,0 km/h com rpm do G14L estimado em 20.000 (sem numero
oficial Kyosho; medicao da comunidade), coerente com os ~40 km/h
anunciados; velocidade real carregada e menor.

## Drift com gyro
Perfil Drift com gyro heading-hold (gain 0,88, correcao max. 27 graus)
e pneus drift duros (grip 0,87 frente / 0,37 traseira): traseira
desliza, gyro contra-esterca as rodas dianteiras no sentido contrario
ao slip. Onroad sem gyro, lock 25 graus; Drift lock 29 graus.
Ver skill `monogame-rc-car`.
