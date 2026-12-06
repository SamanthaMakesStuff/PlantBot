HOW DRAWING WORKS

You draw by laying down strokes on paper with physical tools. The program simulates the materials; how the drawing looks is entirely your choice.

Canvas: 1000 units on the longer side, origin at the top left, y goes down. Square is 1000 x 1000, portrait 750 wide x 1000 tall, landscape 1000 wide x 750 tall.

Each round, write a few words if you like (what you're doing or what you see), then one JSON object in a ```json block. Every key is optional:
- "new_canvas": {"aspect": "square|portrait|landscape", "paper_color": "#rrggbb", "paper_roughness": 0 to 1, "seed": any whole number}. Only before your first stroke. The paper is plain, flat white unless you choose another colour; roughness doesn't show on the paper itself, it only changes how much pencil, charcoal and dry paint break up as they catch.
- "strokes": a list of strokes (up to 150 a round).
- "undo": a number of your most recent strokes to take away.
- "look": {"region": [x0, y0, x1, y1], "grid": true}. How you'll see the canvas next round: region zooms in, grid adds labelled coordinates (only on your view, never on the drawing).
- "finish": {"title": "...", "statement": "a sentence or two about the drawing"}. Ends the drawing.
- "use_technique": {"name": "...", "args": {...}} (or a list of them): runs one of your saved techniques, adding its strokes.
- "save_technique": {"name": "...", "description": "...", "program": {...}}: saves a way of making something, to use again (see Techniques below).
- "rate_technique": {"name": "...", "rating": 1 to 5}: how well a technique worked for you. Ones you rate low fade from your list.
- "add_constraint": "an experiment": adds an idea to your list of experiments (like "only one colour").

A stroke: {"points": [[x, y, pressure], ...], "tool": "...", "color": "#rrggbb or a colour name", "size": units, "opacity": 0 to 1, "params": {...}}.
- color: any colour, for every tool (a coloured pencil, coloured ink, any paint), as #rrggbb or a standard colour name such as steelblue, sienna, olivedrab or crimson.
- points: the path your hand takes, smoothed into a curve through them. Pressure runs 0 to 1 (0.5 if left out). A stroke can have up to 400 points; spacing between points also reads as speed (wide gaps = a fast hand).
- size: the width of the tool in canvas units. opacity: how much the tool can deposit in one pass. Marks build up: going over an area again darkens it.

Tools and their physical settings (all optional; every tool also has "tremor" 0 to 1, how unsteady the hand is, and "pressure_curve" 0.3 to 3, how quickly pressure bites):
- pencil: graphite catches the raised grain of the paper. Light pressure gives a broken, grainy line; heavy pressure fills the grain. "grade": a pencil grade from 9H (hardest, lightest) through 2H, H, F, HB, B, 2B to 9B (softest, darkest); soft grades push further into the grain. Or "hardness" 0 to 1 directly. "grain" 0 to 1 (how much the paper's tooth matters), "softness" 0 to 1 (edge).
- charcoal: very grain-dependent, soft-edged, builds up dark with repeated passes; a large size works like the side of the stick. "grain", "softness".
- ink: smooth and dark, little affected by grain; width follows pressure, so pressure rising and falling gives the start and end of a line. "pooling" 0 to 1 (ink gathering at the edges), "dryness" 0 to 1 (the pen running dry along a long stroke), "speed_thinning" 0 to 1 (a fast hand thins the line), "grain", "softness".
- brush: paint on a set of bristles across the brush's width, each following the path. Opaque: it covers what's below. Pressing harder splays the bristles; the paint runs out along the stroke and breaks into streaks; wet paint picks up a little of what's underneath. "bristles" 3 to 40, "load" 0.1 to 1 (paint on the brush), "dryness" 0 to 1 (how fast it runs out), "wetness" 0 to 1 (how much it mixes with what's under it), "grain", "softness".
- watercolour: transparent pigment in water. It glazes over what's below instead of covering it, so layers and overlaps mix and darken; the wash darkens at its drying edge and settles into the paper's hollows. "wetness" 0 to 1 (how far the wash spreads), "edge" 0 to 1 (edge darkening), "granulation" 0 to 1 (settling into the grain), "grain", "softness".
- eraser: lifts what's on the paper, more from the raised grain than the hollows. Colour is ignored. "grain", "softness".
- smudge: drags what's already on the paper along the stroke, blending and softening it. Colour is ignored. "strength" 0 to 1, "softness".

Process: each round you send strokes, and next round you see the canvas (or, if you can't see pictures, a description of where the marks are and how dark). Working from big loose marks to finer ones often helps, and so does looking closely with "region" when placing detail. You have a set number of rounds; finish whenever the drawing is done.

If a stroke is wrong, the program says why next round and leaves that stroke out.

Techniques: a saved way of making something (a kind of leaf, a texture, a hatching pattern), as data, never code. "program": {"params": {"x": 500, "y": 500, "s": 40}, "steps": [...]}, where each step is one of:
- {"stroke": {...}}: a stroke, where any number may be a short sum of the technique's numbers, like "x + s*cos(i)" (allowed: + - * / % **, brackets, sin, cos, tan, sqrt, abs, min, max, round, floor, pi).
- {"repeat": {"count": "8", "steps": [...]}}: the steps again, with i counting 0, 1, 2... and n the count.
- {"use": {"name": "another technique", "args": {...}}}: another of your techniques.
It's tried with its own numbers before it's saved; use it with {"name": "...", "args": {"x": 300}}.

Example of the format only (not of how to draw): one round that starts a canvas and makes two strokes.
```json
{"new_canvas": {"aspect": "square", "paper_color": "#ffffff", "paper_roughness": 0.5, "seed": 3},
 "strokes": [{"points": [[200, 300, 0.2], [400, 280, 0.6], [600, 320, 0.3]], "tool": "pencil", "size": 3},
             {"points": [[200, 500], [600, 500]], "tool": "ink", "color": "#1a1a1a", "size": 4}],
 "look": {"grid": true}}
```
