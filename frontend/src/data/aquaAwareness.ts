import type { DetectionItemOut } from '../types/api';

export type HazardSeverity = 'dangerous' | 'harmful';

export interface DangerousSpeciesProfile {
  slug: string;
  name: string;
  scientificName: string;
  image: string;
  riskTier: 'Extreme Danger' | 'High Danger' | 'Harmful';
  severity: HazardSeverity;
  hazardSummary: string;
  precaution: string;
  matchedModelClasses: string[];
  modelCoverageNote: string;
  commonsTitle: string;
  commonsUrl: string;
  license: string;
  attribution: string;
}

export const DANGEROUS_SPECIES: DangerousSpeciesProfile[] = [
  {
    slug: 'box-jellyfish',
    name: 'Box Jellyfish',
    scientificName: 'Chironex fleckeri',
    image: '/assets/awareness/box_jellyfish.jpg',
    riskTier: 'Extreme Danger',
    severity: 'dangerous',
    hazardSummary:
      'Translucent cube-shaped bell with trailing stinging tentacles capable of causing severe shock and cardiac arrest within minutes.',
    precaution:
      'Do not touch; exit water slowly without splashing. Flood stings with vinegar (not fresh water) and seek emergency medical help.',
    matchedModelClasses: ['jellyfish'],
    modelCoverageNote: 'Flagged by active model broad class: jellyfish (Harmful / Dangerous alert).',
    commonsTitle: 'Avispa marina.jpg',
    commonsUrl: 'https://commons.wikimedia.org/wiki/File:Avispa_marina.jpg',
    license: 'CC BY-SA 2.0',
    attribution: 'Guido Gautsch, Melbourne, Australia',
  },
  {
    slug: 'portuguese-man-o-war',
    name: "Portuguese Man o' War (Bluebottle)",
    scientificName: 'Physalia physalis',
    image: '/assets/awareness/portuguese_man_o_war.jpg',
    riskTier: 'High Danger',
    severity: 'dangerous',
    hazardSummary:
      'Iridescent blue float with toxic stinging tentacles up to several meters long; even beached specimens can still sting.',
    precaution:
      'Keep clear of floating blue bladders and detached tentacles. Rinse gently with seawater (avoid rubbing) and treat with hot water.',
    matchedModelClasses: ['jellyfish'],
    modelCoverageNote: 'Related visually to jellyfish class; exact colony labeling requires custom weights.',
    commonsTitle: 'Physalia physalis.103 - Praia Urbana (Burela).jpg',
    commonsUrl: 'https://commons.wikimedia.org/wiki/File:Physalia_physalis.103_-_Praia_Urbana_(Burela).jpg',
    license: 'CC BY-SA 4.0',
    attribution: 'Fernando Losada Rodríguez',
  },
  {
    slug: 'stingray',
    name: 'Stingray',
    scientificName: 'Taeniura / Dasyatidae spp.',
    image: '/assets/awareness/stingray.jpg',
    riskTier: 'Harmful',
    severity: 'harmful',
    hazardSummary:
      'Bottom-dwelling rays conceal serrated venomous tail barbs that whip upward defensively when stepped on or startled.',
    precaution:
      'Shuffle feet along sandy shallows ("stingray shuffle") and keep clear of tail spines; soak wounds in tolerable hot water.',
    matchedModelClasses: ['ray'],
    modelCoverageNote: 'Flagged directly by active model class: ray (Harmful Spine alert).',
    commonsTitle: 'Oceania fantail ray (Taeniura lessoni), New Guinea.jpg',
    commonsUrl: 'https://commons.wikimedia.org/wiki/File:Oceania_fantail_ray_(Taeniura_lessoni),_New_Guinea.jpg',
    license: 'CC BY-SA 2.5',
    attribution: 'Aquaimages (English Wikipedia)',
  },
  {
    slug: 'stonefish',
    name: 'Reef Stonefish',
    scientificName: 'Synanceia verrucosa',
    image: '/assets/awareness/stonefish.jpg',
    riskTier: 'Extreme Danger',
    severity: 'dangerous',
    hazardSummary:
      'Master of reef camouflage with 13 needle-sharp venomous dorsal spines capable of piercing thin wetsuit soles and causing intense agony.',
    precaution:
      'Never rest hands or kneel on rocky reef ledges; wear sturdy dive boots and maintain neutral buoyancy.',
    matchedModelClasses: [],
    modelCoverageNote: 'Visual safety reference (active 13-class MBARI weights detect broad fish, not stonefish species).',
    commonsTitle: 'Synanceiidae Synanceia verrucosa 2.jpg',
    commonsUrl: 'https://commons.wikimedia.org/wiki/File:Synanceiidae_Synanceia_verrucosa_2.jpg',
    license: 'CC BY-SA 4.0',
    attribution: 'NasserHalaweh',
  },
  {
    slug: 'lionfish',
    name: 'Red Lionfish',
    scientificName: 'Pterois volitans',
    image: '/assets/awareness/lionfish.jpg',
    riskTier: 'Harmful',
    severity: 'harmful',
    hazardSummary:
      'Ornate striped reef fish carrying 18 venomous fin spines that inject potent protein-based venom upon contact.',
    precaution:
      'Observe from a respectful distance and avoid overhanging crevices where lionfish hover upside down.',
    matchedModelClasses: [],
    modelCoverageNote: 'Visual safety reference (active weights label broad fish class unless custom lionfish weights are loaded).',
    commonsTitle: 'Common lion fish Pterois volitans.jpg',
    commonsUrl: 'https://commons.wikimedia.org/wiki/File:Common_lion_fish_Pterois_volitans.jpg',
    license: 'CC BY 3.0',
    attribution: 'Michael Gäbler',
  },
  {
    slug: 'sea-snake',
    name: 'Banded Sea Snake / Hydrophis',
    scientificName: 'Laticauda / Hydrophis spp.',
    image: '/assets/awareness/sea_snake.jpg',
    riskTier: 'Extreme Danger',
    severity: 'dangerous',
    hazardSummary:
      'Marine reptiles possessing highly potent neurotoxic venom capable of causing respiratory paralysis even from painless small bites.',
    precaution:
      'Remain calm if approached curiously; never grab, block, or chase sea snakes surfacing for air.',
    matchedModelClasses: [],
    modelCoverageNote: 'Visual safety reference (similar elongated shape to eel; requires custom weights for exact species ID).',
    commonsTitle: 'Banded Sea Krait Laticauda colubrina (7976706806).jpg',
    commonsUrl: 'https://commons.wikimedia.org/wiki/File:Banded_Sea_Krait_Laticauda_colubrina_(7976706806).jpg',
    license: 'CC BY-SA 2.0',
    attribution: 'Bernard DUPONT from FRANCE',
  },
  {
    slug: 'sea-urchin',
    name: 'Long-Spined Sea Urchin',
    scientificName: 'Diadema setosum',
    image: '/assets/awareness/sea_urchin.jpg',
    riskTier: 'Harmful',
    severity: 'harmful',
    hazardSummary:
      'Brittle hollow spines break off easily deep inside skin and carry irritating toxins that risk secondary infection.',
    precaution:
      'Watch reef ledges and surge zones carefully; control fin kicks to prevent brushing urchin clusters.',
    matchedModelClasses: [],
    modelCoverageNote: 'Visual safety reference (sea urchins are not separately labeled in active MBARI weights).',
    commonsTitle: 'Erizo diadema (Diadema setosum), Zanzíbar, Tanzania, 2024-06-01, DD 153.jpg',
    commonsUrl: 'https://commons.wikimedia.org/wiki/File:Erizo_diadema_(Diadema_setosum),_Zanz%C3%ADbar,_Tanzania,_2024-06-01,_DD_153.jpg',
    license: 'CC BY-SA 4.0',
    attribution: 'Diego Delso',
  },
  {
    slug: 'cone-snail',
    name: 'Textile Cone Snail',
    scientificName: 'Conus textile',
    image: '/assets/awareness/cone_snail.jpg',
    riskTier: 'Extreme Danger',
    severity: 'dangerous',
    hazardSummary:
      'Patterned predatory marine snail that fires a venomous harpoon-like tooth able to pierce gloves and wetsuit fabric.',
    precaution:
      'Never pick up live patterned seashells underwater or carry them in wetsuit pockets.',
    matchedModelClasses: ['shells'],
    modelCoverageNote: 'Flagged as Caution when model detects shells (never handle unfamiliar live marine shells).',
    commonsTitle: 'Textil-Kegelschnecke (Conus textile)-20080201-RM-164444.jpg',
    commonsUrl: 'https://commons.wikimedia.org/wiki/File:Textil-Kegelschnecke_(Conus_textile)-20080201-RM-164444.jpg',
    license: 'CC BY-SA 4.0',
    attribution: 'Reinhold Möller Ermell',
  },
  {
    slug: 'blue-ringed-octopus',
    name: 'Blue-Ringed Octopus',
    scientificName: 'Hapalochlaena lunulata',
    image: '/assets/awareness/blue_ringed_octopus.jpg',
    riskTier: 'Extreme Danger',
    severity: 'dangerous',
    hazardSummary:
      'Small tidepool octopus that flashes bright blue rings when threatened and carries lethal tetrodotoxin neurotoxin.',
    precaution:
      'Do not reach into empty bottles, cans, or rock crevices; flashing electric-blue rings mean back away immediately.',
    matchedModelClasses: [],
    modelCoverageNote: 'Visual safety reference (octopuses are not separately labeled in active MBARI weights).',
    commonsTitle: 'Hapalochlaena lunulata2.JPG',
    commonsUrl: 'https://commons.wikimedia.org/wiki/File:Hapalochlaena_lunulata2.JPG',
    license: 'CC BY 2.5',
    attribution: 'Jens Petersen',
  },
  {
    slug: 'saltwater-crocodile',
    name: 'Saltwater Crocodile',
    scientificName: 'Crocodylus porosus',
    image: '/assets/awareness/saltwater_crocodile.jpg',
    riskTier: 'Extreme Danger',
    severity: 'dangerous',
    hazardSummary:
      'Massive coastal and estuarine apex ambush predator posing extreme fatal trauma risk in tropical murky waters.',
    precaution:
      'Strictly avoid swimming, wading, or diving in brackish estuaries, mangrove channels, or posted crocodile habitats.',
    matchedModelClasses: [],
    modelCoverageNote: 'Visual safety reference (crocodiles are outside marine MBARI weights).',
    commonsTitle: 'Crocodylus porosus - Wilhelma.jpg',
    commonsUrl: 'https://commons.wikimedia.org/wiki/File:Crocodylus_porosus_-_Wilhelma.jpg',
    license: 'CC BY-SA 3.0',
    attribution: 'H. Zell',
  },
];

export interface ClassHazardInfo {
  severity: HazardSeverity;
  badge: 'Dangerous' | 'Harmful';
  reason: string;
}

const EXACT_CLASS_HAZARDS: Record<string, ClassHazardInfo> = {
  shark: {
    severity: 'dangerous',
    badge: 'Dangerous',
    reason: 'Predatory marine species detected (shark) — maintain safe distance and exit calmly.',
  },
  jellyfish: {
    severity: 'dangerous',
    badge: 'Harmful',
    reason: 'Stinging marine organism detected (jellyfish class — includes harmful/venomous species such as box jellyfish).',
  },
  ray: {
    severity: 'harmful',
    badge: 'Harmful',
    reason: 'Ray detected — stingrays carry venomous tail barbs; avoid touching or stepping near the seabed.',
  },
  eel: {
    severity: 'harmful',
    badge: 'Harmful',
    reason: 'Eel detected — moray/reef eels can deliver harmful bites when startled or cornered.',
  },
  shells: {
    severity: 'harmful',
    badge: 'Harmful',
    reason: 'Marine shell detected — do not pick up unfamiliar live shells bare-handed due to venomous cone snails.',
  },
};

const CUSTOM_HAZARD_KEYWORDS: Array<{ keyword: string; info: ClassHazardInfo }> = [
  { keyword: 'box_jelly', info: { severity: 'dangerous', badge: 'Dangerous', reason: 'Box jellyfish detected — extremely venomous stinging danger.' } },
  { keyword: 'jellyfish', info: { severity: 'dangerous', badge: 'Harmful', reason: 'Jellyfish detected — potential venomous sting hazard.' } },
  { keyword: 'man_o_war', info: { severity: 'dangerous', badge: 'Dangerous', reason: "Portuguese Man o' War detected — toxic stinging tentacles." } },
  { keyword: 'stonefish', info: { severity: 'dangerous', badge: 'Dangerous', reason: 'Stonefish detected — extremely venomous dorsal spines.' } },
  { keyword: 'lionfish', info: { severity: 'harmful', badge: 'Harmful', reason: 'Lionfish detected — venomous fin spines.' } },
  { keyword: 'sea_snake', info: { severity: 'dangerous', badge: 'Dangerous', reason: 'Sea snake detected — potent neurotoxic venom risk.' } },
  { keyword: 'crocodile', info: { severity: 'dangerous', badge: 'Dangerous', reason: 'Crocodile detected — extreme predator danger.' } },
  { keyword: 'octopus', info: { severity: 'harmful', badge: 'Harmful', reason: 'Octopus detected — verify species cleanly before approaching (avoid blue-ringed octopus).' } },
  { keyword: 'urchin', info: { severity: 'harmful', badge: 'Harmful', reason: 'Sea urchin detected — sharp venomous spine puncture risk.' } },
  { keyword: 'cone_snail', info: { severity: 'dangerous', badge: 'Dangerous', reason: 'Cone snail detected — venomous harpoon sting risk.' } },
  { keyword: 'stingray', info: { severity: 'harmful', badge: 'Harmful', reason: 'Stingray detected — venomous tail barb hazard.' } },
  { keyword: 'shark', info: { severity: 'dangerous', badge: 'Dangerous', reason: 'Shark detected — apex marine predator caution.' } },
];

export function getHazardForClass(className: string): ClassHazardInfo | null {
  const norm = className.trim().toLowerCase().replace(/\s+/g, '_');
  if (EXACT_CLASS_HAZARDS[norm]) return EXACT_CLASS_HAZARDS[norm];
  for (const entry of CUSTOM_HAZARD_KEYWORDS) {
    if (norm.includes(entry.keyword)) return entry.info;
  }
  return null;
}

export interface DetectionHazardSummary {
  hasHazard: boolean;
  highestSeverity: HazardSeverity | null;
  flaggedClasses: Array<{ className: string; count: number; info: ClassHazardInfo }>;
  totalFlaggedInstances: number;
  voicePhrase: string;
}

export function assessDetectionHazards(items: DetectionItemOut[]): DetectionHazardSummary {
  const counts = new Map<string, { count: number; info: ClassHazardInfo }>();
  let totalFlaggedInstances = 0;
  let hasDangerous = false;

  for (const item of items) {
    const info = getHazardForClass(item.class_name);
    if (!info) continue;
    totalFlaggedInstances += 1;
    if (info.severity === 'dangerous') hasDangerous = true;
    const prev = counts.get(item.class_name);
    if (prev) prev.count += 1;
    else counts.set(item.class_name, { count: 1, info });
  }

  if (totalFlaggedInstances === 0) {
    return {
      hasHazard: false,
      highestSeverity: null,
      flaggedClasses: [],
      totalFlaggedInstances: 0,
      voicePhrase: '',
    };
  }

  const flaggedClasses = Array.from(counts.entries()).map(([className, data]) => ({
    className,
    count: data.count,
    info: data.info,
  }));

  const namesList = flaggedClasses.map((f) => f.className.replaceAll('_', ' ')).join(', ');
  const levelLabel = hasDangerous ? 'dangerous or harmful' : 'harmful';
  const voicePhrase = `Warning: ${levelLabel} marine life detected (${namesList}). Exercise caution and review AquaAwareness safety guidance.`;

  return {
    hasHazard: true,
    highestSeverity: hasDangerous ? 'dangerous' : 'harmful',
    flaggedClasses,
    totalFlaggedInstances,
    voicePhrase,
  };
}
