from pathlib import Path
import cv2
import albumentations as A 

from preprocess import preprocess

DATA_DIR = Path("data")
TRAIN_DIR = DATA_DIR / "train"

TRAIN_DIR.mkdir(parents=True, exist_ok=True)

NUM_AUGMENTATIONS = 5

transform = A.Compose([
    A.RandomBrightnessContrast(
        brightness_limit=0.15,
        contrast_limit=0.15,
        p=0.8
    ),
    A.RandomGamma(
        gamma_limit=(90, 120),
        p=0.5
    ),
    A.GaussNoise(
        std_range=(0.005, 0.02),
        p=0.2
    ),
    A.PlasmaShadow(
        shadow_intensity_range=(0.1, 0.25),
        roughness=2,
        p=0.4
    )
])

for path in sorted(DATA_DIR.iterdir()):

    if path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
        continue

    image = cv2.imread(str(path))

    if image is None:
        continue

    # Preprocess original image
    processed = preprocess(image)

    cv2.imwrite(
        str(TRAIN_DIR / f"{path.stem}.png"),
        processed
    )

    # Generate augmented images
    for i in range(NUM_AUGMENTATIONS):

        augmented = transform(image=image)["image"]
        processed = preprocess(augmented)

        cv2.imwrite(
            str(TRAIN_DIR / f"{path.stem}_aug_{i}.png"),
            processed
        )

    print(f"Processed {path.name}")

print("Dataset preparation complete.")