import cv2
import easyocr
import re
import base64

reader = easyocr.Reader(['en'], gpu=False, verbose=False)


def encode_image(image):
    success, buffer = cv2.imencode(".png", image)

    if not success:
        return ""

    return base64.b64encode(buffer).decode("utf-8")


def process_plate(image_path):
    image = cv2.imread(image_path)

    if image is None:
        return "", "", ""

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    processed = cv2.bilateralFilter(gray, 11, 17, 17)

    results = reader.readtext(
        processed,
        detail=0,
        allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    )

    candidates = set()

    for result in results:
        cleaned = re.sub(r"[^A-Z0-9]", "", result.upper())

        if re.fullmatch(r"[A-Z]{4}[0-9]{3}", cleaned):
            candidates.add(cleaned)

    if not candidates:
        combined = "".join(results).upper()
        combined = re.sub(r"[^A-Z0-9]", "", combined)

        candidates.update(
            re.findall(r"[A-Z]{4}[0-9]{3}", combined)
        )

    plate = next(iter(candidates)) if len(candidates) == 1 else ""

    original_image = encode_image(image)
    processed_image = encode_image(processed)

    return plate, original_image, processed_image


def recognize_plate(image_path):
    plate, original_image, processed_image = process_plate(image_path)
    return plate