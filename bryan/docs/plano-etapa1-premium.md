# Etapa 1 — passe "premium" (plano, estimativa e limites)

Branch de trabalho desta sessão: `arena/dab5dfeb-open-higgsfield` (base `bryan-visual-base`,
commit `bbab021`). O trabalho entra nessa branch e pode ser mesclado em `bryan-visual-base`;
não é possível criar/trocar de branch nesta sessão.

Referência obrigatória: `referencesbryan-approved-style.png` (raiz). Nada de sprite/billboard/plano
com imagem: tudo é malha + materiais + rig em código.

## Já ajustado neste passe (verificado em preview)

| item | antes | agora |
|---|---|---|
| cabelo | casquete + ~30 mechas finas | 2 camadas de coroa (18 lascas grandes) + 9 médias + 7 de franja + 7 nuca = **volume e silhueta angular** |
| tênis | escuro com bico branco | **claros (creme)** + entressola branca + gola/língua/cadarço/contraforte escuros |
| perfil das mechas | lâmina de 4 anéis | cunha de 5 anéis (ombro largo, ponta afiada) |

## Escopo restante, por item do pedido

1. **Cabelo** — refinar encaixe das lascas, cobrir a nuca, pontas da franja sobre a testa.
2. **Rosto** — pálpebra curvada (hoje é faixa plana), íris com anel, blush nas maçãs, lábios com
   sulco, sobrancelhas mais grossas.
3. **Mãos** — 4 dedos + polegar, 3 falanges/finger → **15 juntas por mão**, pele por falange
   (hoje é uma manopla).
4. **Roupas** — capuz volumoso atrás do pescoço, dobras no tronco e nas mangas, punhos/barra
   canelados com relevo, bolso canguru com sombra, cinto com fivela.
5. **Tênis** — cadarço em cruz, costura do bico, entressola em 2 camadas, logo lateral (geometria).
6. **Rig** — 34 → ~64 juntas (dedos), controles faciais mantidos (olhos, pálpebras, sobrancelha,
   mandíbula, cantos da boca).
7. **Quarto** — kit modular (módulo cama, módulo janela, módulo cômoda, módulo prateleira),
   compacto, silhueta de cidade pela janela, pôsteres, tapete; luz noturna com 2 pontos quentes.

## Estimativa de tempo

Medido nesta máquina (2 núcleos, renderizador em Python): ~5 s por quadro 1000×600 com ~15k
triângulos; personagem com ~25k triângulos ⇒ ~7 s.

| etapa | trabalho | render |
|---|---|---|
| cabelo + rosto (modelagem + 3 previews) | 45 min | 1 min |
| mãos com dedos + juntas | 50 min | 1 min |
| roupas + tênis detalhados | 40 min | 1 min |
| quarto modular + skyline | 40 min | 2 min |
| pranchas finais (turnaround 5 vistas, 6 expressões, 4 detalhes, 3 enquadramentos da sala) | 30 min | **8–10 min** |
| folha de personagem + gallery + GLB (com skin) | 15 min | — |
| **total** | **~3h30** | **~15 min** |

Teste animado de 3–5 s (somente após aprovação): 4,4 s @ 18 fps = 79 quadros ⇒ **~9–11 min**.
Take de 15 s (~15 min) só depois da segunda aprovação.

## Limitações técnicas (para não haver surpresa)

- Renderizador próprio de CPU: **sem GI, SSS, DOF ou refração**; sombra só nas 2 luzes principais;
  antialiasing por supersampling (ss=2 nos heróis).
- Materiais são **por face** (sem texturas pintadas, sem normal map). Detalhe fino = geometria ou
  variação de material por face.
- Rig é **FK por juntas** (sem IK/constraints no arquivo). O `.glb` leva malha + juntas + pesos +
  materiais PBR, mas **não** leva keyframes; a animação vive em `poses.py`.
- Dedos: 3 falanges por dedo, pele rígida por falange — dobra correta, sem dobra macia de luva.
- Custo de render cresce linear no número de triângulos (loop Python por triângulo). Por isso:
  cenário ~7k tri, personagem ~25k tri, e render final em 1000–1500 px por painel.

## Decisões que preciso que você confirme

1. **Tênis claros** (seu texto + prancha) — aplicado. Confirma creme com detalhes escuros?
2. **Moletom**: carvão-azulado da prancha (`#23303f`) ou azul-marinho mais saturado (`#1e2a52`)?
3. **"Do zero"**: recomendo manter a base técnica (renderizador, rig, kit do quarto) e refazer os
   **ativos do personagem** por completo. Se preferir literalmente recomeçar o personagem em outro
   módulo, faço, mas perco ~1 dia de ajustes de rosto já validados.
4. **Escala do quarto**: compacto 3,6 × 3,2 m (recomendo, "quarto compacto" do brief) ou manter o
   atual 5,1 × 4,6 m?

## Bloqueio respeitado

Nenhuma animação nova será produzida até a sua aprovação explícita do modelo e do cenário. O MP4
existente é do estágio anterior e não está sendo apresentado como entrega desta etapa.
