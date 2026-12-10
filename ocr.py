import cv2
import easyocr
import re

reader = easyocr.Reader(['en'], gpu=False, verbose=False)

def recognize_plate(image_path):
    image = cv2.imread(image_path)

    if image is None:
        return ""

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    gray = cv2.bilateralFilter(gray, 11, 17, 17)

    results = reader.readtext(
        gray,
        detail=0,
        allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    )

    plate = "".join(results).upper()
    plate = re.sub(r"[^A-Z0-9]", "", plate)

    return plate