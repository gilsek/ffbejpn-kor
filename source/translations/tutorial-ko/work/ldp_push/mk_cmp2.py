from PIL import Image, ImageDraw
def stack(name, box):
    a=Image.open('release/ui_ko/'+name).convert('RGB')
    b=Image.open('popup_ko_pro3/'+name).convert('RGB')
    w=box[2]-box[0]; h=box[3]-box[1]
    ca=a.crop(box).resize((w*2,h*2),Image.NEAREST); cb=b.crop(box).resize((w*2,h*2),Image.NEAREST)
    o=Image.new('RGB',(w*2,h*4+40),(20,20,20))
    o.paste(cb,(0,0)); o.paste(ca,(0,h*2+20))
    d=ImageDraw.Draw(o); d.text((4,h*2+4),name+'  UP=before DOWN=after',fill=(255,255,0))
    return o
i1=stack('tuto_event_19.png',(0,120,640,320))
i2=stack('tuto38000_2.png',(0,470,640,670))
o=Image.new('RGB',(1280, i1.height+i2.height+10),(20,20,20))
o.paste(i1,(0,0)); o.paste(i2,(0,i1.height+10)); o.save('work/ldp_push/cmp2.png'); print(o.size)
