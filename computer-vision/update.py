import os
import cv2
import torch
import albumentations as A
from pathlib import Path
from anomalib.models import Patchcore
from preprocess import preprocess

# File locations
CHECKPOINT = Path("models/model.ckpt")
UPDATED_CHECKPOINT = Path("models/updated_model.ckpt")
NEW_DIR = Path("data/new")

NUM_AUGMENTATIONS = 5

# Your original augmentation pipeline
augmentation = A.Compose([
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

device = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)

# Find new raw images
image_paths = sorted([
    p for p in NEW_DIR.iterdir()
    if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
])

if not image_paths:
    print("No new images found.")
    exit()

# Load latest checkpoint
source = (
    UPDATED_CHECKPOINT
    if UPDATED_CHECKPOINT.exists()
    else CHECKPOINT
)

print("Loading:", source)

model = Patchcore.load_from_checkpoint(
    str(source),
    backbone="resnet18",
    layers=["layer2", "layer3"],
    coreset_sampling_ratio=0.1,
    map_location="cpu"
)

model = model.to(device)
model.eval()

patchcore = model.model
old_bank = patchcore.memory_bank.detach().cpu()
transform = model.pre_processor.transform


# Extract embeddings from one image
@torch.no_grad()
def extract_embeddings(image):

    # Your cropping and PCA alignment
    image = preprocess(image)

    # Convert BGR to RGB
    image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

    # Convert to tensor
    image = torch.from_numpy(image)
    image = image.permute(2, 0, 1).float() / 255.0

    # Anomalib resize and normalization
    image = transform(image)
    image = image.unsqueeze(0).to(device)

    # Extract features
    features = patchcore.feature_extractor(image)

    features = {
        layer: patchcore.feature_pooler(feature)
        for layer, feature in features.items()
    }

    embedding = patchcore.generate_embedding(features)
    embedding = patchcore.reshape_embedding(embedding)

    return embedding.cpu()


# Process new images
new_embeddings = []

for path in image_paths:

    image = cv2.imread(str(path))

    if image is None:
        raise RuntimeError(f"Could not read {path}")

    # Original image
    new_embeddings.append(extract_embeddings(image))

    # Five augmented images
    for i in range(NUM_AUGMENTATIONS):

        augmented = augmentation(image=image)["image"]

        new_embeddings.append(
            extract_embeddings(augmented)
        )

    print(f"Processed {path.name} (6 versions)")


# Combine embeddings
new_bank = torch.cat(new_embeddings, dim=0)
new_bank = new_bank.to(dtype=old_bank.dtype)

updated_bank = torch.cat(
    [old_bank, new_bank],
    dim=0
)

# Load original checkpoint structure
checkpoint = torch.load(
    source,
    map_location="cpu",
    weights_only=False
)

# Replace memory bank
checkpoint["state_dict"]["model.memory_bank"] = updated_bank

# Save updated checkpoint safely
temp_path = UPDATED_CHECKPOINT.with_suffix(".tmp")
torch.save(checkpoint, temp_path)
os.replace(temp_path, UPDATED_CHECKPOINT)

print("Original memory bank:", old_bank.shape)
print("Added embeddings:", new_bank.shape)
print("Updated memory bank:", updated_bank.shape)
print("Saved to:", UPDATED_CHECKPOINT)