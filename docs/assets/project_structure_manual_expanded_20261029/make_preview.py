"""Assemble contact sheets of rendered documentation diagrams; no image editing of research data."""
from pathlib import Path
from PIL import Image,ImageDraw

OUT=Path(__file__).resolve().parent
for lang in ('zh','en'):
    sheet=Image.new('RGB',(1920,1750),'white')
    draw=ImageDraw.Draw(sheet)
    for i in range(21):
        p=OUT/f'diagram-{lang}-{i+1:02}.png'
        with Image.open(p) as source:
            img=source.convert('RGB')
            img.thumbnail((620,210))
            x=(i%3)*640+10
            y=(i//3)*250+30
            draw.text((x,y-20),f'{lang.upper()} diagram {i+1:02}',fill='black')
            sheet.paste(img,(x,y+(210-img.height)//2))
    sheet.save(OUT/f'contact-{lang}.png')
print('two diagram contact sheets created')
