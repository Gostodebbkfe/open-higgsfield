# Arena — tarefa: reconstrução 3D do Bryan

Repositório: `Gostodebbkfe/open-higgsfield`
Branch: `bryan-visual-base`

## Leia antes de começar
1. `README-BRYAN.md`
2. `docs/bryan-visual-direction.md`
3. Este briefing e os READMEs dentro de `references/`.

## Referências visuais
A referência composta original está na raiz como `referencesbryan-approved-style.png` (nome/path legado). Ela é uma prancha geral de direção visual, não substitui as pranchas individuais abaixo.

Organização das referências individuais esperadas:
- `references/character/bryan-turnaround.webp` — frente, perfil, 3/4 e costas.
- `references/expressions/bryan-expressions.webp` — expressões faciais.
- `references/poses/bryan-poses.png` — poses corporais e ações.
- `references/environment/bedroom-overview.png` — visão geral do quarto.
- `references/environment/bedroom-mise-en-scene.png` — Bryan integrado ao quarto/composição.
- `references/environment/bedroom-window.png` — janela, cortinas e vista.
- `references/lighting/lighting-materials.png` — paleta, materiais e iluminação.

**Importante:** se algum arquivo individual ainda não estiver presente, não invente nem substitua por outra imagem. Informe qual caminho está faltando e solicite o upload antes de iniciar a modelagem final. A prancha composta pode orientar a direção geral enquanto isso.

## Objetivo
Construir Bryan e o quarto como ativos 3D reais, editáveis e reutilizáveis. O personagem deve manter a mesma identidade em todos os ângulos e expressões: cabelo escuro/castanho volumoso e facetado, rosto estilizado expressivo, moletom azul-marinho, calça cáqui e tênis claros. Preserve proporções e aparência das referências.

## Entregáveis da primeira etapa
1. Modelo 3D completo de Bryan, com malha/geometria e materiais editáveis.
2. Rig corporal e facial funcional, incluindo olhos, piscadas e boca.
3. Cena 3D editável do quarto, com cama, janela, cortinas e móveis essenciais.
4. Turnaround do personagem: frente, costas, perfis e três quartos.
5. Prancha de expressões: neutra, sono/cansaço, bocejo, preocupação e demais expressões de referência.
6. Bryan integrado ao quarto em vários enquadramentos.

Renders e pranchas são apenas para inspeção; não substituem arquivos-fonte 3D. Não use sprites, billboards, planos com imagens ou ilustrações 2D como substitutos do modelo e da cena.

## Otimização
O cenário deve ser compacto e modular, com geometria e iluminação eficientes. Priorize detalhe visual no Bryan e elementos importantes do quarto, sem construir um ambiente enorme ou aumentar desnecessariamente o custo de render. A entrega deve ser 3D real, mas com pipeline leve e reutilizável.

## Fluxo de aprovação
- Primeiro entregue os ativos 3D e prévias para inspeção.
- Pare e aguarde aprovação explícita do usuário.
- Só depois produza um teste animado de 3–5 segundos.
- Aguarde nova aprovação antes de avançar para um take de 15 segundos.
- Não produza o episódio completo nesta tarefa.

## Limites
Trabalhe somente na branch `bryan-visual-base`. Não altere a branch principal, não modifique a aplicação OpenHiggsfield sem necessidade e não apague nem sobrescreva arquivos existentes. Se algum requisito não puder ser atendido, explique a limitação antes de mudar o escopo.
