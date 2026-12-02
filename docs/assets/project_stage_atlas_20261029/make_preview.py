"""Contact sheets for the seventeen new stage diagrams only."""
from pathlib import Path
from PIL import Image,ImageDraw

OUT=Path(__file__).resolve().parent
for lang in ('zh','en'):
    for group in range(2):
        start=1+group*9
        end=min(start+9,18)
        sheet=Image.new('RGB',(1800,1700),'white')
        draw=ImageDraw.Draw(sheet)
        for position,i in enumerate(range(start,end)):
            img=Image.open(OUT/f'diagram-{lang}-{i:02}.png').convert('RGB')
            img.thumbnail((575,510))
            x=10+(position%3)*600;y=35+(position//3)*560
            draw.text((x,y-20),f'{lang.upper()} stage diagram {i:02}',fill='black')
            sheet.paste(img,(x+(575-img.width)//2,y))
        sheet.save(OUT/f'contact-{lang}-{group+1}.png')
print('four stage contact sheets created')
