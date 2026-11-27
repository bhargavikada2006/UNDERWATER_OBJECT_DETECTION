from __future__ import annotations

from typing import Dict, List
from app.schemas.common import CategoryCoverage

CATEGORY_MARINE_LIFE = "Marine Life"
CATEGORY_NATURAL_ENV = "Natural Environment"
CATEGORY_WASTE = "Waste & Pollution"
CATEGORY_HUMAN_DIVER = "Human & Diver"
CATEGORY_EQUIPMENT = "Equipment"
CATEGORY_VALUABLE = "Valuable / Recoverable Object"
CATEGORY_STRUCTURES = "Structures & Vehicles"
CATEGORY_OTHER = "Other Supported"

# Backwards-compatible alias
CATEGORY_PEOPLE_EQUIP = CATEGORY_EQUIPMENT

CATEGORY_ORDER = [
    CATEGORY_MARINE_LIFE,
    CATEGORY_NATURAL_ENV,
    CATEGORY_WASTE,
    CATEGORY_VALUABLE,
    CATEGORY_HUMAN_DIVER,
    CATEGORY_EQUIPMENT,
    CATEGORY_STRUCTURES,
]

CLASS_TO_CATEGORY: Dict[str, str] = {
    # Marine life
    "fish": CATEGORY_MARINE_LIFE,
    "eel": CATEGORY_MARINE_LIFE,
    "shark": CATEGORY_MARINE_LIFE,
    "jellyfish": CATEGORY_MARINE_LIFE,
    "ray": CATEGORY_MARINE_LIFE,
    "starfish": CATEGORY_MARINE_LIFE,
    "crab": CATEGORY_MARINE_LIFE,
    "shells": CATEGORY_MARINE_LIFE,
    "shell": CATEGORY_MARINE_LIFE,
    "turtle": CATEGORY_MARINE_LIFE,
    "animal_misc": CATEGORY_MARINE_LIFE,
    "bird": CATEGORY_MARINE_LIFE,
    "octopus": CATEGORY_MARINE_LIFE,
    "squid": CATEGORY_MARINE_LIFE,
    "shrimp": CATEGORY_MARINE_LIFE,
    "lobster": CATEGORY_MARINE_LIFE,
    "sea_urchin": CATEGORY_MARINE_LIFE,
    "urchin": CATEGORY_MARINE_LIFE,
    # Natural environment
    "plant": CATEGORY_NATURAL_ENV,
    "seaweed": CATEGORY_NATURAL_ENV,
    "kelp": CATEGORY_NATURAL_ENV,
    "coral": CATEGORY_NATURAL_ENV,
    "rock": CATEGORY_NATURAL_ENV,
    "rocks": CATEGORY_NATURAL_ENV,
    "stone": CATEGORY_NATURAL_ENV,
    "sand": CATEGORY_NATURAL_ENV,
    "terrain": CATEGORY_NATURAL_ENV,
    # Waste & pollution
    "trash": CATEGORY_WASTE,
    "plastic": CATEGORY_WASTE,
    "plastic_bag": CATEGORY_WASTE,
    "plastic_bottle": CATEGORY_WASTE,
    "plastic_container": CATEGORY_WASTE,
    "beverage_can": CATEGORY_WASTE,
    "bottle": CATEGORY_WASTE,
    "can": CATEGORY_WASTE,
    "tire": CATEGORY_WASTE,
    "net": CATEGORY_WASTE,
    "fishing_net": CATEGORY_WASTE,
    "rope": CATEGORY_WASTE,
    "debris": CATEGORY_WASTE,
    "garbage": CATEGORY_WASTE,
    "pbottle": CATEGORY_WASTE,
    "pbag": CATEGORY_WASTE,
    "metal": CATEGORY_WASTE,
    "glass": CATEGORY_WASTE,
    "rubber": CATEGORY_WASTE,
    # Valuable / recoverable personal objects
    "ring": CATEGORY_VALUABLE,
    "chain": CATEGORY_VALUABLE,
    "gold_chain": CATEGORY_VALUABLE,
    "silver_chain": CATEGORY_VALUABLE,
    "necklace": CATEGORY_VALUABLE,
    "pendant": CATEGORY_VALUABLE,
    "watch": CATEGORY_VALUABLE,
    "bracelet": CATEGORY_VALUABLE,
    "earrings": CATEGORY_VALUABLE,
    "coin": CATEGORY_VALUABLE,
    "key": CATEGORY_VALUABLE,
    "smartphone": CATEGORY_VALUABLE,
    "wallet": CATEGORY_VALUABLE,
    "sunglasses": CATEGORY_VALUABLE,
    "jewelry": CATEGORY_VALUABLE,
    # Human & diver
    "diver": CATEGORY_HUMAN_DIVER,
    "scuba_diver": CATEGORY_HUMAN_DIVER,
    "diving_suit": CATEGORY_HUMAN_DIVER,
    "person": CATEGORY_HUMAN_DIVER,
    "human": CATEGORY_HUMAN_DIVER,
    "swimmer": CATEGORY_HUMAN_DIVER,
    # Equipment
    "rov": CATEGORY_EQUIPMENT,
    "diving_equipment": CATEGORY_EQUIPMENT,
    "camera": CATEGORY_EQUIPMENT,
    "robot": CATEGORY_EQUIPMENT,
    "tool": CATEGORY_EQUIPMENT,
    "sensor": CATEGORY_EQUIPMENT,
    "probe": CATEGORY_EQUIPMENT,
    # Structures & vehicles
    "boat": CATEGORY_STRUCTURES,
    "ship": CATEGORY_STRUCTURES,
    "shipwreck": CATEGORY_STRUCTURES,
    "wreck": CATEGORY_STRUCTURES,
    "pipe": CATEGORY_STRUCTURES,
    "pipeline": CATEGORY_STRUCTURES,
    "structure": CATEGORY_STRUCTURES,
}

DOMAIN_EXAMPLES: Dict[str, List[str]] = {
    CATEGORY_MARINE_LIFE: ["fish", "turtles", "sharks", "jellyfish", "rays", "crabs", "starfish", "eels"],
    CATEGORY_NATURAL_ENV: ["coral", "rocks", "stones", "sand", "seaweed", "aquatic plants"],
    CATEGORY_WASTE: ["trash", "plastic bags", "plastic bottles", "beverage cans", "fishing nets", "ropes"],
    CATEGORY_VALUABLE: ["ring", "gold chain", "watch", "smartphone", "coin", "key", "bracelet", "wallet"],
    CATEGORY_HUMAN_DIVER: ["scuba divers", "diving suits", "swimmers"],
    CATEGORY_EQUIPMENT: ["ROVs", "underwater cameras", "sensors", "tools"],
    CATEGORY_STRUCTURES: ["boats", "shipwrecks", "pipes", "submerged infrastructure"],
}


def map_class_to_category(class_name: str) -> str:
    """Map an actual model class label to a standardized underwater domain category."""
    normalized = class_name.strip().lower().replace(" ", "_")
    if normalized in CLASS_TO_CATEGORY:
        return CLASS_TO_CATEGORY[normalized]
    for token, category in CLASS_TO_CATEGORY.items():
        if token in normalized:
            return category
    return CATEGORY_OTHER


def is_waste_category(category: str, class_name: str = "") -> bool:
    """Return True when a detection belongs to Waste & Pollution."""
    if category == CATEGORY_WASTE:
        return True
    return map_class_to_category(class_name) == CATEGORY_WASTE


def build_taxonomy_coverage(supported_classes: List[str]) -> List[CategoryCoverage]:
    """Compare actually loaded model classes against standardized underwater domain categories."""
    grouped: Dict[str, List[str]] = {cat: [] for cat in CATEGORY_ORDER}
    for cls in supported_classes:
        cat = map_class_to_category(cls)
        if cat not in grouped:
            grouped[cat] = []
        grouped[cat].append(cls)

    coverage: List[CategoryCoverage] = []
    for cat in CATEGORY_ORDER:
        sup = grouped.get(cat, [])
        sup_lower = {s.lower() for s in sup}
        not_sup = [
            ex for ex in DOMAIN_EXAMPLES[cat]
            if ex.lower().rstrip("s") not in {s.rstrip("s") for s in sup_lower}
        ]
        coverage.append(
            CategoryCoverage(
                category=cat,
                supported_classes=sup,
                not_supported_examples=not_sup,
                is_supported=len(sup) > 0,
            )
        )
    if grouped.get(CATEGORY_OTHER):
        coverage.append(
            CategoryCoverage(
                category=CATEGORY_OTHER,
                supported_classes=grouped[CATEGORY_OTHER],
                not_supported_examples=[],
                is_supported=True,
            )
        )
    return coverage
