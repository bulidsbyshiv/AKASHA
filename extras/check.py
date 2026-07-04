from PIL import Image
img = Image.open('AKASHA_METATRONCUBE.png').convert('RGBA')
print(img.getpixel((0,0)))
