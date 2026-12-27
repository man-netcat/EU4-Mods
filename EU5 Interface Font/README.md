# EU5 Interface Font

EU4's interface text in Noto Serif, the font of EU5's interface. The small text gets taller lowercase letters at
nearly the same width, so it still fits EU4's boxes. It only replaces files in `gfx/fonts`; map names, the chat and
the debug font stay as they are.

To rebuild the fonts, with the font files from an EU5 install:

```sh
EU4_GAME=/path/to/eu4 EU5_GAME=/path/to/eu5/game python3 tools/build_fonts.py
```
