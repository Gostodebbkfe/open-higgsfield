# Bryan — personagem 3D + quarto (Etapa 1 + teste de animação)

Tudo aqui é **geometria de verdade**: malha, rig e materiais gerados por código em Python
(numpy), renderizados por um rasterizador próprio. Não há sprites, billboards nem planos
com imagem — as imagens desta pasta são *renders de inspeção* do mesmo modelo 3D.

Referência visual aprovada: `../referencesbryan-approved-style.png` (na raiz do repositório).

## Estrutura

```
bryan/
  src/bryan3d/
    mesh.py        primitivas (caixa, superelipsoide, revolve, extrude, tube, superfície paramétrica)
    render.py      rasterizador: z-buffer, sombra (shadow map), Blinn-Phong, ACES, bloom, grão
    rig.py         Skeleton/Joint (FK), Skin com pesos por vértebra (chain_weights / rigid_weights)
    character.py   Bryan: proporções, materiais, pele por partes, cabelo, rosto, sapatos
    room.py        quarto: parede, janela com céu estrelado, cortinas, cama, criado-mudo, tapete, pôster
    poses.py       expressões nomeadas + poses e linha do tempo do teste de animação
    anim.py        renderiza o teste de animação (MP4 + GIF)
    make_assets.py renders de inspeção (turnaround, expressões, poses, sala, luz, materiais)
    make_gallery.py monta a folha de personagem e o gallery.html
    glb.py         exportador glTF 2.0 (.glb), inclusive com skin/juntas
  models/
    bryan.glb      personagem com hierarquia de juntas, pesos e materiais PBR
    room.glb       cenário estático
  renders/         PNGs de inspeção + animation_test.mp4 / .gif
  boards/          folha de personagem composta
  gallery.html     galeria navegável (vídeo + imagens)
```

## Bryan

- 28 partes, ~15 mil triângulos, sombreamento **facetado** (low-poly cartoon), um único
  modelo consistente visto de qualquer ângulo.
- Proporções semi-chibi: cabeça+cabelo ≈ 1/3,3 da altura, pernas curtas, tênis chunky.
- Cabelo: casquete que acompanha o crânio deformado + ~30 mechas angulares (topo, bangs, costeletas, nuca).
- Rosto: olhos (esclera, íris, pupila, dois brilhos), pálpebras superior/inferior com linha de cílios,
  sobrancelhas angulares, nariz com narinas, boca com lábios e cavidade.
- Roupa: moletom escuro com capuz/carcela, cordões e bolso canguru; calça cargo com bolsos;
  tênis preto e branco com solado em duas camadas, cadarços e contraforte.

### Rig

34 juntas (`root, hips, spine, chest, neck, head, jaw`, `eye/lid_up/lid_low/brow` L/R,
`mouth_corner` L/R, `mouth_up`, `mouth_lo`, ombro/braço/antebraço/mão, coxa/canela/pé/dedos).
Pele por partes com pesos suaves ao longo das cadeias (tronco, braços, pernas) e rígidos nos
acessórios. O rosto abre e fecha com a mandíbula (`jaw`), pisca deslizando as pálpebras, e as
sobrancelhas/bocas têm controles próprios.

### Expressões disponíveis

`neutral`, `joy`, `sadness`, `surprise`, `sleepy`, `worry`, `yawn` (+ `blink`), aplicáveis a
qualquer pose — veja `poses.expression(nome)`.

## Quarto

Composição do cenário aprovado preservada: janela com luar azul, lua e estrelas, cortinas,
cama de madeira com edredom, travesseiros e cabeceira, criado-mudo com luminária quente,
tapete, pôster e prateleira com livros e planta. Luz: luar direcional frio (com sombra),
luminária pontual quente (com sombra), rebote azul da janela e um kicker quente.

## Teste de animação (Etapa 2)

`renders/animation_test.mp4` — 4,4 s a 18 fps (80 quadros): Bryan acorda sentado na cama,
boceja e se alonga, levanta e caminha pelo quarto. Roteiro em `poses.KEYS` / `poses.pose_at`.

```
python3 -m bryan3d.anim --fps 18 --width 800 --height 480
```

## Como regerar

```bash
cd bryan/src
python3 -m bryan3d.make_assets          # renders de inspeção (use --quick para prévia)
python3 -m bryan3d.anim                 # teste de animação
python3 -m bryan3d.make_gallery         # folha de personagem + gallery.html
python3 -c "from bryan3d import character as C, room as R, glb; \
p,s,l=C.build_bryan(); R.add_materials(l); \
glb.export_character(p,s,l,'../models/bryan.glb'); \
glb.export_static(R.build_room(), l, '../models/room.glb', name='Room')"
```

Requisitos: `numpy`, `pillow`; `imageio` + `imageio-ffmpeg` apenas para escrever o MP4.

## Limitações conhecidas

- O renderizador é de CPU e escrito para inspeção: sem GI, sem refração, sombra só nas duas
  luzes principais e antialiasing por supersampling (não é um render de produção tipo Cycles).
- O `.glb` do Bryan leva malha + juntas + pesos + materiais PBR. Curvas/controladores de
  animação (keyframes) ficam no código Python (`poses.py`), não no GLB — dá para recriá-los em
  qualquer DCC a partir das juntas exportadas.
- O sorriso/alegria usam o mesmo controle da boca; expressões extremas (grito, choro) precisariam
  de mais formas faciais.
