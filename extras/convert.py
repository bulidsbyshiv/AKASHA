from PIL import Image

img = Image.open('AKASHA_METATRONCUBE.png').convert('RGBA')
data = img.getdata()
new_data = []

bg_color = (248, 244, 237)
dark_bg = (15, 15, 20, 255)

for item in data:
    r, g, b, a = item
    
    # Calculate how close this pixel is to the background color
    diff = abs(r - bg_color[0]) + abs(g - bg_color[1]) + abs(b - bg_color[2])
    
    if diff < 50:
        # It's essentially the background color, make it dark
        new_data.append(dark_bg)
    else:
        # For anti-aliased edge pixels, we want to darken them so they blend with the dark background
        # We can blend the pixel with dark_bg based on its difference from the original background
        # Max difference is roughly 255*3. Let's use a simple ratio.
        ratio = min(1.0, diff / 150.0)
        
        new_r = int(r * ratio + dark_bg[0] * (1 - ratio))
        new_g = int(g * ratio + dark_bg[1] * (1 - ratio))
        new_b = int(b * ratio + dark_bg[2] * (1 - ratio))
        
        new_data.append((new_r, new_g, new_b, 255))

img.putdata(new_data)
img.save('akasha_v3.ico', format='ICO', sizes=[(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)])
print("Successfully generated akasha_v3.ico with smart dark background.")
