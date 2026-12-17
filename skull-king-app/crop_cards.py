import os
from PIL import Image

def crop_grid(image_path, rows, cols, output_prefix="card"):
    """
    Crops a grid image (rows x cols) into individual card images.
    """
    if not os.path.exists(image_path):
        print(f"Archivo no encontrado: {image_path}")
        return []

    output_dir = os.path.join(os.path.dirname(__file__), "public", "img", "cards")
    os.makedirs(output_dir, exist_ok=True)

    cropped_files = []
    with Image.open(image_path) as img:
        width, height = img.size
        card_w = width / cols
        card_h = height / rows

        count = 1
        for r in range(rows):
            for c in range(cols):
                left = int(c * card_w)
                top = int(r * card_h)
                right = int((c + 1) * card_w)
                bottom = int((r + 1) * card_h)

                cropped = img.crop((left, top, right, bottom))
                out_name = f"{output_prefix}_{count}.jpg"
                out_path = os.path.join(output_dir, out_name)
                cropped.save(out_path, quality=95)
                cropped_files.append(out_path)
                print(f"Recortada: {out_name} ({cropped.size})")
                count += 1

    return cropped_files

if __name__ == "__main__":
    downloads = r"C:\Users\lucas\Downloads"
    
    # Try cropping palos.jpg (3 cards side by side)
    palos_path = os.path.join(downloads, "palos.jpg")
    if os.path.exists(palos_path):
        print("--- Recortando palos.jpg ---")
        crop_grid(palos_path, rows=1, cols=3, output_prefix="suit_crop")

    # Try cropping otr.jpg (2x2 or 2x3 grid)
    otr_path = os.path.join(downloads, "otr.jpg")
    if os.path.exists(otr_path):
        print("--- Recortando otr.jpg ---")
        crop_grid(otr_path, rows=3, cols=2, output_prefix="special_crop")

    # Try cropping 1000070129.jpg
    highres_path = os.path.join(downloads, "1000070129.jpg")
    if os.path.exists(highres_path):
        print("--- Recortando 1000070129.jpg ---")
        crop_grid(highres_path, rows=3, cols=3, output_prefix="grid_crop")
