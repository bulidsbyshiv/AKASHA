from fpdf import FPDF

pdf = FPDF()
pdf.add_page()
pdf.set_font("Arial", size=11)

with open(r'C:\Users\Admin\OneDrive\Desktop\What_AKASHA_Can_Do.txt', 'r', encoding='utf-8') as f:
    text = f.read()

# Clean emojis since fpdf base fonts don't support them
clean_text = text.encode('ascii', 'ignore').decode('ascii')

pdf.multi_cell(0, 7, clean_text)
pdf.output(r'C:\Users\Admin\OneDrive\Desktop\What_AKASHA_Can_Do.pdf')
print("PDF created.")
