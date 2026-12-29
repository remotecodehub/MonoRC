# MonoRC

Jogo de corrida/drift de automodelos RC 1:10 em MonoGame 3.8.7-preview.1 e .NET 11.

## Fluxo do jogo

Sem argumentos, o jogo abre no fluxo normal:

1. **Splash clássica do MonoGame** (1,6 s): a imagem oficial `splash.png` dos templates do MonoGame (logo MG laranja + "MONOGAME" em fundo branco), exibida como é, sem texto customizado por cima. Origem: pacote `MonoGame.Templates.CSharp` 3.8.7-preview.1, template `MonoGame.EmptyGame.CSharp` (`Resources/Android/drawable-xxxhdpi/splash.png`, 1920×1080), em `Content/Assets/Splash/MonoGameSplash.png`; licença MIT da MonoGame Foundation registrada em `Content/Assets/LICENSE`.
2. **Tela do título** (1,8 s): **MonoRC** em Vegapunk variante riscada, com tagline localizada.
3. **Intro** (4,5 s): os quatro carrinhos correndo e driftando na pista de teste em câmera lenta (time scale 0,35), com o nome do jogo em fonte grande Vegapunk riscada sobreposto e letterbox. É uma cinemática **em tempo real** usando a própria cena/carros em perfil Drift (não um arquivo de vídeo): mais robusto multiplataforma que o `VideoPlayer` e sempre coerente com os assets atuais.
4. **Menu principal** em Vegapunk variante **sem risco**: Garagem, Corrida, Eventos, Ajustes e Sair (Garage/Race/Events/Options/Exit em en-US), sobre a corrida automática ao fundo.

Qualquer tecla (exceto **B/O/D**, inertes fora da cena de teste) ou clique avança/pula splash, título e intro; **Esc** durante essas etapas vai direto ao menu. No menu: **↑/↓** ou **W/S** selecionam, **Enter/Espaço** confirma, mouse passa/clica. Garagem, Corrida e Eventos abrem telas placeholder localizadas ("Em breve", voltar com Esc/Enter/clique) — a cena de teste **não** é reutilizada como Corrida. Ajustes abre a tela de ajustes; Sair fecha o jogo. (Em pt-BR o item é "Ajustes", não "Opções", porque a Vegapunk não desenha diacríticos do alfabeto latino; as strings visíveis pt-BR evitam acentos pelo mesmo motivo.)

### Cena de teste (`--test`)

A cena de teste (corrida automática/manual dos quatro carros) só é executada com a flag na linha de comando:

```sh
dotnet run --project Platforms/DesktopGL -- --test
```

A grafia `—test` (em dash) e `-test` também são aceitas como aliases; o padrão documentado é `--test`. Com a flag, o comportamento anterior é preservado integralmente (setas/W/S/A/X, Tab troca de carro, B alterna body shell, C câmera, O/D perfil, R reinicia, Espaço pausa). **A troca de modo (O = Onroad, D = Drift) e a troca de shell (B) só funcionam na cena de teste**: no fluxo normal (splash, título, intro, menu, Ajustes e placeholders) essas teclas são inertes — não alteram perfil nem shell e nem pulam splash/título/intro; a intro segue em Drift e o fundo do menu com a shell padrão. Em Ajustes, o idioma cicla só com ←/→.

### Localização

Strings do fluxo/menu/ajustes/título ficam em arquivos `.resx` padrão do .NET em `Source/Localization/` (`Strings.resx` neutro/fallback en-US e `Strings.pt-BR.resx`), lidas via `ResourceManager`. A cultura é detectada do sistema: sistema **pt-BR** usa pt-BR; **qualquer outra cultura** do sistema usa o fallback **en-US**. Em **Ajustes → Idioma** é possível ignorar o sistema e forçar **en-US** ou **pt-BR** (ou voltar a Automático/sistema) com ←/→; a escolha aplica **sem reiniciar** e persiste em `settings.json` na pasta de dados do usuário (`ApplicationData/MonoRC/`).

### Fonte Vegapunk

Título/intro usam a Vegapunk riscada (cutout) e o menu a variante sem risco, via SpriteFonts do Content Builder (`Content/Assets/Fonts/VegapunkTitle.spritefont` e `VegapunkMenu.spritefont`). A família fornecida no repositório (`Content/Assets/Fonts/vegapunk-font/`, Vegapunk FREE da FactoryType) só inclui o estilo Regular riscado; a variante limpa é derivada em runtime do mesmo atlas (preenchimento da faixa do risco), mantendo métricas e desenho da mesma fonte. Atenção à licença: os termos fornecidos com a cópia FREE (Freebies License, ver `Content/Assets/LICENSE`) proíbem uso em jogo/app nativo/web e redistribuição do arquivo da fonte — antes de distribuir o MonoRC é preciso uma licença adequada da FactoryType cobrindo uso em jogo. A fonte é embedada apenas como atlas SpriteFont rasterizado, nunca como arquivo de fonte.

## Estrutura

- `Source/` contém o jogo compartilhado, compilado diretamente por cada plataforma.
- `Platforms/DesktopGL/`, `Android/`, `iOS/` e `WebGL2/` contêm os pontos de entrada e a configuração de cada plataforma.
- `Content/` contém o projeto de pipeline, as regras em `Builder/Builder.cs` e os assets em `Assets/`. Cada plataforma executa o mesmo builder com seu próprio destino. O WebGL2 gera os arquivos em `wwwroot/Content/`.

## Pré-requisitos

Instale o SDK .NET 11 e os workloads `android`, `ios` e `wasm-tools` conforme as plataformas desejadas. iOS requer macOS e Xcode compatível com o workload. Android requer JDK e Android SDK com a plataforma da versão usada pelo workload. WebGL2 requer navegador com WebGL2.

```sh
dotnet workload install android ios wasm-tools
dotnet restore MonoRC.slnx
```

No Mac usado para a validação, o workload WebAssembly foi instalado em uma cópia do SDK em `~/.local/share/monorc-dotnet` por falta de privilégios de escrita no SDK global. Para usar esse SDK no build WebGL2:

```sh
export DOTNET_ROOT="$HOME/.local/share/monorc-dotnet"
export PATH="$DOTNET_ROOT:$PATH"
dotnet publish Platforms/WebGL2 -c Debug -o /tmp/monorc-web-publish
python3 -m http.server 8765 --directory /tmp/monorc-web-publish/wwwroot
```

Abra `http://localhost:8765/`. Para iOS, use o SDK global compatível com o Xcode instalado. Para Android, os caminhos locais usados foram `~/Library/Android/sdk` e `~/.local/share/monorc-jdk`.

## Builds

```sh
dotnet build Platforms/DesktopGL
dotnet run --project Platforms/DesktopGL
dotnet build Platforms/Android -p:AndroidSdkDirectory="$HOME/Library/Android/sdk" -p:JavaSdkDirectory="$HOME/.local/share/monorc-jdk"
dotnet build Platforms/iOS -p:RuntimeIdentifier=iossimulator-arm64 -p:CodesignEnabled=false
```

Para instalar o app no simulador iniciado, use `xcrun simctl install booted "$PWD/Platforms/iOS/bin/Debug/net11.0-ios/iossimulator-arm64/MonoRC.iOS.app"` e `xcrun simctl launch booted project.MonoGame.MonoRC.iOS`.

Na animação automática, o TT02, o FlyingFish, o Tamiya M-07 Concept (M07Concept, FWD) e o Kyosho FAZER Mk2 FZ02 (KyoshoFazerMk2Fz02, 4WD RTR) disputam uma corrida na rota da pista: largam lado a lado, cada um no ritmo do seu perfil/powertrain do manifesto (FlyingFish em Drift, os demais em Onroad), com linhas de corrida diferentes e ultrapassagens pela diferença de desempenho. As câmeras acompanham o líder e o título mostra quem lidera.

Ao apertar qualquer seta (ou W/S/A/X), você assume o carro selecionado: W/↑ acelera (em ré, primeiro freia até parar), S/↓ ou X freia até parar e depois engata a ré (velocidade negativa limitada pelo `reverseSpeedFactor` do perfil), ←/→ (ou A) esterçam. Os outros carros continuam disputando a corrida no modo automático. **Tab** cicla o carro controlado entre os quatro (TT02 → FlyingFish → M07Concept → KyoshoFazerMk2Fz02): o carro solto volta imediatamente ao automático, reentrando na rota no ponto mais próximo sem teleporte, e o novo fica manual; apertar Tab durante a corrida também entrega o carro recém-selecionado ao jogador. O título da janela indica o carro controlado, o modo (incluindo RÉ) e a velocidade. Use O para Onroad e D para Drift no carro controlado.

Os carros têm colisão: cada manifesto carrega uma cápsula medida do modelo (bloco `collision`, gerado por `add_collisions.py` da skill `monogame-rc-car` como última etapa do pipeline). Carro-carro separa as cápsulas e troca a componente normal da velocidade (empurrão com restituição baixa, em qualquer combinação automático/manual; o carro automático empurrado desvia da linha e volta suavemente). Carro-pista usa a mesma cápsula varrida contra a malha de obstáculos da pista, deslizando ao longo da barreira sem travar direção ou ré.

Espaço pausa a prévia, C alterna a câmera e R reinicia a corrida dos quatro. Ao dirigir, a visão fica entre Follow Person e First Person. Após 10 segundos sem comandos de direção, o carro controlado também volta ao automático e a corrida segue com os quatro.

No perfil Drift (tecla D), os quatro carros usam gyro e pneus de drift
duros, definidos no manifesto de cada carro
(`profiles.drift.gyro`/`tires`): o grip traseiro menor quebra a
traseira, o nariz aponta para dentro da curva e heading e velocidade
giram juntos mantendo o ângulo de drift (~26 graus), com as rodas
dianteiras em contra-esterço pelo gyro (drift de verdade, não
deslizamento diagonal com o carro reto). Soltar a direção recupera o
grip e endireita. O título mostra a correção do gyro. Onroad não usa
gyro. Ganhos/correção máxima por carro: TT02 0.8/24 graus, FlyingFish
0.9/28 graus, M07Concept (FWD) 1.0/30 graus, KyoshoFazerMk2Fz02 0.88/27 graus. Validação visual de
drift: `MONORC_DRIFT_CAPTURE_DIR=<dir>` roda um drift roteirizado com
câmera top-down e salva frames a cada 0,5 s.

Direção sensível à velocidade: o ângulo das rodas persegue o comando
com taxa de servo limitada, o esterço máximo efetivo diminui com a
velocidade e a taxa de curva segue o modelo bicicleta
(`v / entre-eixos * tan(esterço)`) limitada pela aceleração lateral
dos pneus — o carro descreve um arco progressivo calculado pela
velocidade (parado não gira; em velocidade o arco abre), em vez de
deslocar instantaneamente para o lado. Parâmetros por perfil no
manifesto (`steeringSpeedReferenceMps`, `steeringSpeedSensitivity`,
`courseRateResponseDegreesPerSecond2`). A mudança de sentido
(direita→esquerda) responde mais rápido que a entrada inicial:
taxas assimétricas de reversão do servo, do jerk da curva e da
transição do slip (`steeringReversalRateDegreesPerSecond`,
`courseRateReversalResponseDegreesPerSecond2`,
`rearSlipReversalRateMultiplier`) atuam só enquanto o carro cruza
o centro/zero, sem salto lateral na entrada.

## Body shells

Os quatro chassis usam body shells selecionáveis com a tecla **B**, que
cicla o catálogo inteiro (8 shells; Audi 90 quattro IMSA GTO por
padrão): Audi 90 quattro IMSA GTO, RX-7 VeilSide Fortune, BMW E34
[stance style], 2006 Dodge Challenger Concept, Ford Torino 500
Station Wagon 1971, Honda Civic Type R FK8, Toyota AE86 Black Limited
Kouki e Toyota GR Yaris Rally WRC — todos extraídos de assets
Sketchfab de terceiros (atribuição e licença CC-BY 4.0 em
`Content/Assets/LICENSE`, embedada no build; Weslley modificou cada
asset removendo rodas/interior/mecânica e adaptando a 1:10 RC).

Cada shell tem o **próprio manifesto**
(`Content/Assets/BodyShells/<shell>/Runtime/shell.json`, schema v2:
id, título/autor/licença/fonte, dimensões normalizadas, fit/mount,
colisão gerada, arquivos e bloco `livery` preparando a futura
implementação de livery — materiais, tiles do atlas e UVs da fonte
preservados, `liveries: []`, `status: unassigned`). **Nenhuma shell é
vinculada a um chassi Assembled** (`chassisBinding: null`) nem
referenciada nos manifestos dos carros: o jogo carrega o catálogo
(`Content/Assets/BodyShells/catalog.json`, gerado dos manifestos pela
skill `monogame-rc-body-shell`) e adapta o fit em runtime a cada
carro a partir dos dados que o manifesto do carro já tem
(entre-eixos, pivôs das rodas, largura do pneu). A colisão é gerada
junto com a shell (cápsula dos bounds normalizados no manifesto da
shell), escalada com o mesmo fit e substituindo a cápsula do chassi
enquanto montada; alternar com **B** atualiza os shapes e o nome no
título da janela. Nenhum asset gerado contém scripts — os scripts
vivem só em `.agents/skills/monogame-rc-body-shell/scripts/`.

Body posts expostos acima do shell são cortados flush com a
superfície por `trim_body_posts.py` da skill, somente onde há
exposição real confirmada visualmente. Validação visual:
`MONORC_SHELL_CAPTURE_DIR=<dir>` captura, para **cada shell do
catálogo**, os quatro chassis (TT02, FlyingFish, M07Concept, KyoshoFazerMk2Fz02) lado a
lado em dois ângulos (frente 3/4 e traseira 3/4) na cena de teste,
com `shell-capture.log` identificando shell/índice de cada frame.

Texturas das shells: o extract força o carregamento das texturas da origem (paths quebrados de FBX resolvidos para `textures/`) e reproduz manualmente as cores onde a origem não tem textura (ex. Civic FK8 OBJ sem MTL); `scripts/refresh_shell_texture.py` na skill reconstrói só o atlas de uma shell existente. Origem por material em `livery.materials[].textureOrigin` no `shell.json`.


As rodas dianteiras esterçam visualmente com o ângulo efetivo
(jogador + contra-esterço do gyro no Drift), com geometria
Esterço máximo (lock central) nas faixas de RC real 1:10: Onroad
20-30 graus e Drift 20-35 graus por carro (TT02 25/28, FlyingFish
25/29, M07Concept 24/28, KyoshoFazerMk2Fz02 25/29), com a roda interna via Ackermann ainda
dentro da faixa; o lock efetivo diminui com a velocidade.
Ackermann: a roda interna à curva esterça mais que a externa
(`RcWheelPose.WheelSteeringAngle`); as traseiras só giram.
Validação: `MONORC_WHEEL_CAPTURE_DIR=<dir>` captura close-ups
determinísticos do eixo dianteiro (Onroad esquerda/direita nos
quatro carros, Drift com contra-esterço, controle reto) e da
câmera First Person com Audi/RX-7, com log dos ângulos.
A câmera First Person fica a 0,17 m do chão (antes 0,13 m, na
altura/abaixo do teto do shell), logo acima da linha do capô.
