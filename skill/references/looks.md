# Choosing a look

The look should come from the film's own world, so that someone who knows the film smiles at the first screen. Start from these questions: When and where is it set? What printed or painted thing would exist there? What is the light like? Is the film sincere, silly or tense? Then pick a medium, a palette and a lettering idea that agree with each other.

Describe the qualities, not an artist's name: medium, line, light, palette, texture. It gives steadier results, and some image tools refuse names.

| Film | Look | Lettering | Page |
|---|---|---|---|
| Jingle All the Way | 1990s superhero comic, bold ink, halftone, newsprint | white speech balloon | red and gold, snowy city, string lights |
| Titanic | sweeping painted cartoon epic: luminous high-contrast light, deep teal sea against amber lamplight, glowing rim light, fine brushwork on softly exaggerated faces | cream ocean-liner menu card with thin art nouveau border | deep teal, brass rivets, slow dark water |
| Die Hard | dark animated-noir action: black shadow shapes, angular jaws, one hard light, night blue with fire orange | yellow caption box with rough black edge | tower at night, lit window grid, vent slats |
| Christmas with the Kranks | warm mid-century magazine-cover oil painting: gentle humour, rosy faces, every household detail, soft window light | handwritten line on a small white gift tag | cream paper, red masthead, snowy suburban street |
| The Princess Bride | storybook ink and watercolour, deckled edges | hand-lettered ribbon | old book pages |
| Ghostbusters | 1980s cel animation with airbrushed slime glow | green neon balloon | brick firehouse, night sky |
| Jaws | bold flat 1970s screen-printed travel poster | block capitals on a beach sign | sea rising up the page |
| The Wizard of Oz | hand-tinted theatre lobby card | gold title-card script | sepia at the top turning to colour |
| Alien | grainy cathode-ray terminal art, green on black with one amber light | terminal text line | scan lines, ship corridor |
| Clueless | glossy 1990s teen-magazine collage, cut-out edges | sticker | plaid |

These are starting points. A new film deserves its own idea, so do not hand out the nearest row. Two films from the same decade or season should still look different.

Fields in `board.json`:
- `art.look` finishes the sentence "Redraw it as ...". One rich sentence.
- `art.lettering` finishes "Add exactly ..." and must be one object that holds the words. Use `"none"` when words would spoil the style; the page then prints the line under the picture.
- A picture named `style.jpg` or `style.png` in the board's folder is sent along as a style reference, if the user has one.

Likeness matters more than style. If faces drift, tone the exaggeration down in `art.look`.
