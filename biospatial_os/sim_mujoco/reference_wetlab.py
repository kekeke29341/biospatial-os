"""Reference wet-lab MJCF built from photo inventory (2026-11-13).

Four reference stills (clinical island / teaching bay / multichannel /
inverted-microscope culture) were diffed against the prior MuJoCo arm cell
(``lab_arm._scene_xml``: deck + centrifuge + hotel + 4 plates + racks).

This module:
1. Declares the full gap inventory (``GAP_INVENTORY``).
2. Writes ``assets/mujoco/reference_wetlab.xml`` — a standalone room scene.
3. Emits a dressing fragment that ``lab_arm`` can splice in as *fixed*
   props (no freejoints → existing keyframes / WP harness stay valid).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ASSET_XML = ROOT / "assets" / "mujoco" / "reference_wetlab.xml"
GAP_JSON = ROOT / "docs" / "benchmarks" / "2026-11-13" / "mujoco_reference_gaps.json"

# ---------------------------------------------------------------------------
# Gap inventory — every photo element absent from the prior arm cell
# ---------------------------------------------------------------------------

GAP_INVENTORY: list[dict[str, Any]] = [
    # Image 1 — clinical island
    {"id": "central_island", "source": "img1", "kind": "furniture",
     "note": "Wood-grain island cabinet + white top + 3 drawers"},
    {"id": "overhead_glass_shelf", "source": "img1", "kind": "furniture",
     "note": "Metal frame + 2 glass shelves over island"},
    {"id": "compound_microscope", "source": "img1", "kind": "instrument",
     "note": "Upright white/black compound microscope"},
    {"id": "monitor_island", "source": "img1", "kind": "IT",
     "note": "Thin-bezel monitor with bio GUI"},
    {"id": "keyboard_mouse", "source": "img1", "kind": "IT",
     "note": "Black wired keyboard + mouse"},
    {"id": "blue_tube_rack_filled", "source": "img1", "kind": "labware",
     "note": "Blue rack with clear tubes (prior rack was empty brown box)"},
    {"id": "beakers_flasks_cylinders", "source": "img1", "kind": "glassware",
     "note": "Beakers, Erlenmeyer (blue liquid), graduated cylinders"},
    {"id": "red_cap_vials", "source": "img1", "kind": "labware",
     "note": "Rows of small red-capped vials"},
    {"id": "white_storage_boxes", "source": "img1", "kind": "consumable",
     "note": "White boxes on overhead shelves"},
    {"id": "lab_stool_white", "source": "img1", "kind": "furniture",
     "note": "White round-seat stools with chrome base + casters"},
    {"id": "pedestal_drawers", "source": "img1", "kind": "furniture",
     "note": "White 5-drawer pedestal + mobile cart"},
    {"id": "pc_tower", "source": "img1", "kind": "IT",
     "note": "Black desktop under right desk"},
    {"id": "amber_reagent_bottles", "source": "img1", "kind": "glassware",
     "note": "Dark brown / clear reagent bottles on wall shelf"},
    {"id": "frosted_windows", "source": "img1", "kind": "architecture",
     "note": "Vertical frosted window panels"},
    {"id": "wood_floor", "source": "img1", "kind": "architecture",
     "note": "Wood-look laminate (prior was checker plane)"},
    {"id": "under_shelf_lights", "source": "img1", "kind": "lighting",
     "note": "Integrated under-shelf fluorescent strips"},
    # Image 2 — teaching / organism bay
    {"id": "black_top_benches", "source": "img2", "kind": "furniture",
     "note": "Thick black epoxy tops on gray metal frames"},
    {"id": "wire_shelving_casters", "source": "img2", "kind": "furniture",
     "note": "Chrome wire / solid shelves on casters"},
    {"id": "aquarium_tanks", "source": "img2", "kind": "specimen",
     "note": "Glass tanks with blue actinic / freshwater look"},
    {"id": "potted_plants", "source": "img2", "kind": "specimen",
     "note": "Terracotta pots with leafy plants"},
    {"id": "grow_lights", "source": "img2", "kind": "lighting",
     "note": "Purple/pink LED grow bars"},
    {"id": "taxidermy_birds", "source": "img2", "kind": "specimen",
     "note": "Mounted waterfowl on upper shelves"},
    {"id": "anatomical_skeletons", "source": "img2", "kind": "specimen",
     "note": "Two standing human skeletons"},
    {"id": "specimen_jars", "source": "img2", "kind": "specimen",
     "note": "Wet-collection glass jars"},
    {"id": "fume_hood", "source": "img2", "kind": "instrument",
     "note": "6 ft fume hood + control panel + stickers"},
    {"id": "imac_stand", "source": "img2", "kind": "IT",
     "note": "iMac on height-adjustable mobile stand"},
    {"id": "power_cord_reels", "source": "img2", "kind": "utility",
     "note": "Red retractable ceiling cord reels"},
    {"id": "hazard_waste_bin", "source": "img2", "kind": "safety",
     "note": "Red biohazard / hazardous waste bin"},
    {"id": "black_stool_footrest", "source": "img2", "kind": "furniture",
     "note": "Black stools with circular footrests"},
    {"id": "ceiling_ducts_projector", "source": "img2", "kind": "architecture",
     "note": "Exposed ducts, track lights, ceiling projector"},
    {"id": "support_pillars", "source": "img2", "kind": "architecture",
     "note": "White square structural pillars"},
    # Image 3 — multichannel pipetting
    {"id": "multichannel_pipette_8", "source": "img3", "kind": "tool",
     "note": "8-channel pipette with clear tips + pink liquid"},
    {"id": "well_plate_pink_media", "source": "img3", "kind": "labware",
     "note": "96-well plate held with visible pink fill (detail)"},
    {"id": "scientist_mannequin", "source": "img3+img4", "kind": "agent",
     "note": "Static gloved scientist proxy (lab coat) — visual only"},
    # Image 4 — inverted microscope culture
    {"id": "inverted_microscope", "source": "img4", "kind": "instrument",
     "note": "Inverted scope: stage above objectives, overhead condenser"},
    {"id": "culture_flask_t25", "source": "img4", "kind": "labware",
     "note": "T-flask with pink media + blue cap"},
    {"id": "petri_dish", "source": "img4", "kind": "labware",
     "note": "Clear petri dish / lid on bench"},
    {"id": "mini_centrifuge", "source": "img4", "kind": "instrument",
     "note": "Benchtop microcentrifuge with curved lid + LCD"},
    {"id": "sterilin_boxes", "source": "img4", "kind": "consumable",
     "note": "Cardboard consumable boxes on shelf"},
    {"id": "caution_sign", "source": "img4", "kind": "safety",
     "note": "Yellow caution triangle on shelving"},
    {"id": "second_microscope", "source": "img4", "kind": "instrument",
     "note": "Background second microscope"},
    {"id": "ethanol_squirt", "source": "img1+img4", "kind": "consumable",
     "note": "70% EtOH wash bottle (real-bench clutter)"},
    {"id": "pipette_stand_singles", "source": "img1+img4", "kind": "tool",
     "note": "Single-channel pipette carousel / stand"},
    {"id": "kimwipe_box", "source": "img1", "kind": "consumable",
     "note": "Tissue / Kimwipe box"},
    # Batch 2 — real-lab research / registry heroes (2026-11-13)
    {"id": "biosafety_cabinet", "source": "research", "kind": "instrument",
     "note": "BSC with sash, stainless work surface, front grille, HEPA box"},
    {"id": "incubator_co2", "source": "research", "kind": "instrument",
     "note": "CO₂ incubator: outer door + inner glass + flask shelves"},
    {"id": "freezer_minus80", "source": "research", "kind": "instrument",
     "note": "ULT freezer farm unit with dual doors + cryoboxes"},
    {"id": "freezer_minus20", "source": "research", "kind": "instrument",
     "note": "−20 °C upright freezer"},
    {"id": "fridge_4c", "source": "research", "kind": "instrument",
     "note": "4 °C media fridge"},
    {"id": "thermocycler_96", "source": "research", "kind": "instrument",
     "note": "96-well cycler with hinged lid + silver block + LCD"},
    {"id": "vortex_mixer", "source": "research", "kind": "instrument",
     "note": "Benchtop vortex with rubber cup"},
    {"id": "balance_analytical", "source": "research", "kind": "instrument",
     "note": "Analytical balance with draft shield"},
    {"id": "water_bath", "source": "research", "kind": "instrument",
     "note": "Heated water bath tank"},
    {"id": "liquid_handler_ot2", "source": "research", "kind": "instrument",
     "note": "OT-2-class deck with SBS slots"},
    {"id": "autoclave_benchtop", "source": "research", "kind": "instrument",
     "note": "Benchtop autoclave"},
    {"id": "cryo_dewar", "source": "research", "kind": "instrument",
     "note": "LN2 dewar on casters"},
    {"id": "sink_eyewash", "source": "research", "kind": "safety",
     "note": "Lab sink + eyewash station"},
    {"id": "sharps_container", "source": "research", "kind": "safety",
     "note": "Yellow sharps bin"},
    {"id": "fire_extinguisher", "source": "research", "kind": "safety",
     "note": "Wall-mounted extinguisher"},
    {"id": "spill_kit", "source": "research", "kind": "safety",
     "note": "Spill kit cabinet / bin"},
    {"id": "lab_door", "source": "research", "kind": "architecture",
     "note": "Entry door (half-open) + frame"},
    {"id": "whiteboard", "source": "research", "kind": "furniture",
     "note": "Wall whiteboard / schedule board"},
    {"id": "wall_cabinets", "source": "research", "kind": "furniture",
     "note": "Upper wall cabinets over benches"},
    {"id": "track_lights", "source": "img2", "kind": "lighting",
     "note": "Ceiling track light cans"},
    {"id": "cryobox_rack", "source": "research", "kind": "labware",
     "note": "Cryoboxes inside / beside ULT"},
    {"id": "orbital_shaker", "source": "research", "kind": "instrument",
     "note": "Orbital shaker with flask clamps"},
    {"id": "heat_block", "source": "research", "kind": "instrument",
     "note": "Dry heat block"},
    {"id": "nanodrop", "source": "research", "kind": "instrument",
     "note": "NanoDrop-class spectrophotometer"},
    {"id": "gel_box", "source": "research", "kind": "instrument",
     "note": "Legacy teaching slab gel + PSU (prefer automated CE: TapeStation/QIAxcel)"},
    {"id": "second_scientist", "source": "img2", "kind": "agent",
     "note": "Second staff mannequin near teaching bay"},
    {"id": "lab_cart_tall", "source": "img1+img2", "kind": "furniture",
     "note": "Tall instrument cart with shelves"},
    {"id": "co2_tank", "source": "research", "kind": "utility",
     "note": "CO₂ gas cylinder next to incubator"},
    # Batch 3 — denser wet-lab heroes
    {"id": "plate_reader", "source": "research", "kind": "instrument",
     "note": "Microplate reader with tray slot"},
    {"id": "qpcr_machine", "source": "research", "kind": "instrument",
     "note": "qPCR instrument"},
    {"id": "chemical_cabinet", "source": "research", "kind": "furniture",
     "note": "Yellow flammable / acid cabinet"},
    {"id": "ice_machine", "source": "research", "kind": "instrument",
     "note": "Flake ice machine"},
    {"id": "dishwasher_lab", "source": "research", "kind": "instrument",
     "note": "Lab glassware washer"},
    {"id": "pcr_workstation", "source": "research", "kind": "instrument",
     "note": "Dead-air PCR hood"},
    {"id": "plate_washer", "source": "research", "kind": "instrument",
     "note": "ELISA plate washer"},
    {"id": "hotplate_stirrer", "source": "research", "kind": "instrument",
     "note": "Hotplate magnetic stirrer"},
    {"id": "ph_meter", "source": "research", "kind": "instrument",
     "note": "pH meter + electrode stand"},
    {"id": "microwave_lab", "source": "research", "kind": "instrument",
     "note": "Lab microwave"},
    {"id": "solvent_cabinet", "source": "research", "kind": "furniture",
     "note": "Small under-bench solvent cabinet"},
    {"id": "more_stools", "source": "img2", "kind": "furniture",
     "note": "Extra black stools around teaching table"},
    {"id": "glove_box_wall", "source": "research", "kind": "consumable",
     "note": "Wall-mounted glove box dispenser"},
    {"id": "paper_towel", "source": "research", "kind": "consumable",
     "note": "Paper towel dispenser by sink"},
    {"id": "clock_wall", "source": "research", "kind": "architecture",
     "note": "Wall clock"},
    {"id": "emergency_shower", "source": "research", "kind": "safety",
     "note": "Emergency shower head + pull handle"},
    {"id": "aquarium_detail", "source": "img2", "kind": "specimen",
     "note": "Extra tanks + driftwood / coral proxies"},
    {"id": "overhead_projector_screen", "source": "img2", "kind": "architecture",
     "note": "Pull-down projection screen"},
    # Batch 4 — tissue-culture suite details (UMN/Cornell/UMass + Commons photos)
    {"id": "bsc_interior_clutter", "source": "photo:commons+SOP", "kind": "instrument",
     "note": "BSC: tip boxes L, waste R, EtOH, serological aid, media bottle"},
    {"id": "vacuum_aspirator_trap", "source": "photo:SOP", "kind": "instrument",
     "note": "Vacuum trap flask with bleach + tubing (pink waste)"},
    {"id": "serological_pipette_aid", "source": "photo:SOP", "kind": "tool",
     "note": "Electric pipette gun + wrapped stripettes box"},
    {"id": "cell_counter", "source": "photo:UMass", "kind": "instrument",
     "note": "Countess-class automated cell counter"},
    {"id": "bead_bath", "source": "photo:SOP", "kind": "instrument",
     "note": "37 °C bead / water bath with media bottles"},
    {"id": "tc_media_fridge", "source": "photo:SOP", "kind": "instrument",
     "note": "Dedicated media fridge at TC room door"},
    {"id": "second_bsc", "source": "photo:UMass", "kind": "instrument",
     "note": "Second Class II BSC in culture suite"},
    {"id": "second_incubator_stack", "source": "photo:UMass", "kind": "instrument",
     "note": "Extra CO₂ incubator (stack / second unit)"},
    {"id": "tc_inverted_scope_station", "source": "photo:Cornell", "kind": "instrument",
     "note": "TC-room inverted scope + kimwipe + EtOH (no spray on optics)"},
    {"id": "refrigerated_centrifuge", "source": "photo:Cornell", "kind": "instrument",
     "note": "Allegra/Eppendorf-class refrigerated benchtop centrifuge"},
    {"id": "tip_waste_bag_stand", "source": "photo:SOP", "kind": "safety",
     "note": "Small biohazard bag stand for tips under hood"},
    {"id": "uv_bsc_lamp", "source": "photo:commons", "kind": "instrument",
     "note": "BSC UV sterilisation lamp bar (Commons UV Sterilisation.jpg)"},
    {"id": "n2_gas_cylinder", "source": "photo:Skouta", "kind": "utility",
     "note": "N₂ cylinder beside CO₂ (chem/TC utility)"},
    {"id": "drying_rack", "source": "photo:Skouta", "kind": "furniture",
     "note": "Pegboard drying rack above sink"},
    {"id": "gel_doc_imager", "source": "research", "kind": "instrument",
     "note": "Gel documentation imager hood"},
    {"id": "western_blot_tank", "source": "research", "kind": "instrument",
     "note": "Wet transfer / blot tank + power supply"},
    {"id": "rocker_2d", "source": "research", "kind": "instrument",
     "note": "2D rocker for blots"},
    {"id": "ro_di_water", "source": "photo:VDC", "kind": "utility",
     "note": "RO/DI water tower / faucet"},
    {"id": "undercounter_fridge", "source": "photo:VDC", "kind": "instrument",
     "note": "Built-in undercounter lab fridge"},
    {"id": "corridor_partition", "source": "photo:BioLinc", "kind": "architecture",
     "note": "Corridor + glass partition to culture suite"},
    {"id": "coat_hooks", "source": "photo:SOP", "kind": "furniture",
     "note": "Lab-coat hooks at TC room entry"},
    {"id": "hemocytometer", "source": "photo:SOP", "kind": "labware",
     "note": "Glass hemocytometer on scope station"},
    {"id": "t75_flask_stack", "source": "photo:SOP", "kind": "labware",
     "note": "Stack of sterile T75 flasks on TC shelf"},
    {"id": "falcon_tube_rack_50", "source": "photo:SOP", "kind": "labware",
     "note": "50 mL conical rack near centrifuge"},
    {"id": "mobile_bench", "source": "photo:VDC", "kind": "furniture",
     "note": "Mobile lab bench on casters"},
    # Batch 5 — imaging / freezer farm / support (Fredonia, Berkeley CTAF, UW GS, LIMR)
    {"id": "confocal_microscope", "source": "photo:Fredonia+UMD", "kind": "instrument",
     "note": "Confocal enclosure + laser tower + stage incubator"},
    {"id": "fluorescent_microscope", "source": "research", "kind": "instrument",
     "note": "Upright fluorescence scope with mercury/LED lamp house"},
    {"id": "flow_cytometer", "source": "photo:LIMR+Berkeley", "kind": "instrument",
     "note": "Attune/FACSCanto-class analyzer with fluidics cart"},
    {"id": "facs_sorter", "source": "photo:UW+UMD", "kind": "instrument",
     "note": "Aria-class cell sorter in secondary containment"},
    {"id": "cryostat", "source": "photo:Berkeley+Fredonia", "kind": "instrument",
     "note": "Cryostat microtome with refrigerated chamber"},
    {"id": "ultracentrifuge", "source": "photo:Fredonia", "kind": "instrument",
     "note": "Floor ultracentrifuge with vacuum chamber lid"},
    {"id": "superspeed_centrifuge", "source": "photo:LIMR", "kind": "instrument",
     "note": "Sorvall-class superspeed floor centrifuge"},
    {"id": "freezer_farm_row", "source": "photo:UW GS", "kind": "instrument",
     "note": "Row of backup −80 freezers on emergency power"},
    {"id": "ln2_high_capacity", "source": "photo:FLMNH+LIMR", "kind": "instrument",
     "note": "High-capacity LN2 freezer + bulk tank + frost vapor"},
    {"id": "autoclave_floor", "source": "photo:LIMR+UW", "kind": "instrument",
     "note": "Floor autoclave for glasswash/waste alcove"},
    {"id": "glasswash_station", "source": "photo:UW", "kind": "instrument",
     "note": "Glass washing sink + carts"},
    {"id": "media_prep_cart", "source": "photo:UW", "kind": "furniture",
     "note": "Media prep cart with bottles and stir plate"},
    {"id": "electroporator", "source": "photo:Berkeley", "kind": "instrument",
     "note": "GenePulser / Nucleofector-class electroporator"},
    {"id": "qubit_fluorometer", "source": "photo:Fredonia", "kind": "instrument",
     "note": "Qubit fluorometer for NA quantification"},
    {"id": "tape_station", "source": "photo:UW+Agilent", "kind": "instrument",
     "note": "Agilent 4200 TapeStation (435×510×445 mm) — primary automated electrophoresis"},
    {"id": "cable_tray_gas", "source": "research", "kind": "utility",
     "note": "Overhead cable tray + vacuum/CO2 stub lines"},
    {"id": "floor_tape_aisle", "source": "research", "kind": "architecture",
     "note": "Yellow aisle floor tape / keep-clear markings"},
    {"id": "exit_sign", "source": "research", "kind": "safety",
     "note": "Illuminated EXIT sign over door"},
    {"id": "pedestrian_walking", "source": "research", "kind": "agent",
     "note": "Walking scientist mannequins in main aisle"},
    {"id": "desk_bay", "source": "photo:LIMR", "kind": "furniture",
     "note": "Write-up desk bay separated from wet benches"},
    {"id": "sensaphone_panel", "source": "photo:UW", "kind": "utility",
     "note": "Freezer farm alarm / sensaphone panel"},
    {"id": "dry_ice_bin", "source": "photo:LIMR", "kind": "utility",
     "note": "Dry ice distribution bin"},
    {"id": "hypoxia_chamber", "source": "photo:Berkeley", "kind": "instrument",
     "note": "Biospherix-style hypoxia chamber proxy"},
    # Batch 6 — genomics / chromatography / climate rooms (FAU, Yale, LSU, GSU)
    {"id": "walk_in_cold_room", "source": "photo:Yale+GSU", "kind": "architecture",
     "note": "Walk-in 4 °C cold room with AKTA inside"},
    {"id": "warm_room", "source": "photo:UW", "kind": "architecture",
     "note": "Constant-temp warm room with floor shaker"},
    {"id": "darkroom", "source": "photo:FAU+GSU", "kind": "architecture",
     "note": "Film darkroom + X-Omat developer"},
    {"id": "sanger_3130", "source": "photo:LSU+GSU", "kind": "instrument",
     "note": "ABI 3130xl capillary Sanger sequencer"},
    {"id": "miseq", "source": "photo:Yale", "kind": "instrument",
     "note": "Illumina MiSeq-class NGS"},
    {"id": "novaseq", "source": "photo:Yale", "kind": "instrument",
     "note": "NovaSeq-class floor sequencer"},
    {"id": "hplc_analytical", "source": "photo:FAU+GSU", "kind": "instrument",
     "note": "Analytical HPLC with UV detector + autosampler"},
    {"id": "fplc_akta", "source": "photo:FAU+GSU", "kind": "instrument",
     "note": "ÄKTA / NGC preparative FPLC"},
    {"id": "bioanalyzer", "source": "photo:Yale+FAU", "kind": "instrument",
     "note": "Agilent Bioanalyzer 2100"},
    {"id": "covaris", "source": "photo:Yale+LSU", "kind": "instrument",
     "note": "Covaris / Bioruptor DNA shearing"},
    {"id": "speedvac", "source": "photo:FAU", "kind": "instrument",
     "note": "SpeedVac concentrator"},
    {"id": "lyophilizer", "source": "photo:FAU", "kind": "instrument",
     "note": "Freeze dryer / lyophilizer"},
    {"id": "maldi_tof", "source": "photo:FAU", "kind": "instrument",
     "note": "MALDI-TOF mass spectrometer"},
    {"id": "luminometer", "source": "photo:FAU", "kind": "instrument",
     "note": "Plate luminometer"},
    {"id": "bioreactor", "source": "photo:FAU", "kind": "instrument",
     "note": "Benchtop bioreactor"},
    # Batch 7 — gowning / waste / drop-off / densify
    {"id": "ppe_gowning", "source": "research", "kind": "furniture",
     "note": "PPE rack: coats, face shields, shoe covers"},
    {"id": "chemical_cage", "source": "research", "kind": "furniture",
     "note": "Locked chemical storage cage"},
    {"id": "biohazard_bag_rack", "source": "research", "kind": "safety",
     "note": "Autoclave bag rack for solid waste"},
    {"id": "sample_dropoff_fridge", "source": "photo:LSU", "kind": "instrument",
     "note": "Client sample drop-off mini fridge"},
    {"id": "lims_workstation", "source": "photo:Yale+LSU", "kind": "IT",
     "note": "LIMS / client workstation PC desk"},
    {"id": "sonication_chamber", "source": "photo:LSU", "kind": "instrument",
     "note": "Enclosed sonication chamber"},
    {"id": "floor_shaker_incubator", "source": "photo:FAU", "kind": "instrument",
     "note": "MaxQ / Innova floor shaker-incubator"},
    {"id": "blue_pippin", "source": "photo:LSU", "kind": "instrument",
     "note": "BluePippin size-selection"},
    {"id": "kingfisher", "source": "photo:Yale", "kind": "instrument",
     "note": "KingFisher nucleic acid extraction"},
    {"id": "hamilton_star", "source": "photo:Yale", "kind": "instrument",
     "note": "Hamilton NGS STAR liquid handler"},
    # Batch 8 — histology / radio / more
    {"id": "paraffin_embedder", "source": "photo:Berkeley", "kind": "instrument",
     "note": "Paraffin embedding station"},
    {"id": "microtome", "source": "photo:Saitou", "kind": "instrument",
     "note": "Rotary microtome"},
    {"id": "xray_irradiator", "source": "photo:LIMR", "kind": "instrument",
     "note": "Cabinet X-ray irradiator"},
    {"id": "scintillation_counter", "source": "photo:UMD", "kind": "instrument",
     "note": "Liquid scintillation counter"},
    {"id": "typhoon_scanner", "source": "photo:LSU", "kind": "instrument",
     "note": "Typhoon phosphor / fluorescence imager"},
    {"id": "fire_blanket", "source": "research", "kind": "safety",
     "note": "Wall fire blanket case"},
    {"id": "first_aid", "source": "research", "kind": "safety",
     "note": "First-aid cabinet"},
    {"id": "phone_emergency", "source": "research", "kind": "safety",
     "note": "Emergency wall phone"},
    {"id": "waste_solvent_can", "source": "research", "kind": "safety",
     "note": "Red solvent waste safety can"},
    {"id": "ladder_step", "source": "research", "kind": "furniture",
     "note": "Step stool for high shelves"},
    # Batch 9 — plant/insect / QC densify
    {"id": "plant_growth_chamber", "source": "research", "kind": "instrument",
     "note": "Reach-in plant growth chamber with grow lights"},
    {"id": "insectary_cage", "source": "research", "kind": "specimen",
     "note": "Insect rearing cage stack"},
    {"id": "ri_bench", "source": "research", "kind": "architecture",
     "note": "Radioisotope-marked bench with plexi shield"},
    {"id": "geiger_counter", "source": "research", "kind": "instrument",
     "note": "Survey meter on RI bench"},
    {"id": "fragment_analyzer", "source": "photo:Yale", "kind": "instrument",
     "note": "Capillary fragment analyzer"},
    {"id": "digital_pcr", "source": "photo:Yale", "kind": "instrument",
     "note": "Absolute Q / droplet digital PCR"},
    {"id": "epmotion", "source": "photo:Yale", "kind": "instrument",
     "note": "epMotion liquid handler"},
    {"id": "labchip", "source": "photo:Yale", "kind": "instrument",
     "note": "LabChip GX microfluidic analyzer"},
    {"id": "pacbio", "source": "photo:Yale", "kind": "instrument",
     "note": "PacBio Sequel-class long-read sequencer"},
    {"id": "10x_chromium", "source": "photo:Yale", "kind": "instrument",
     "note": "10x Genomics Chromium controller"},
    {"id": "server_rack_lims", "source": "photo:Yale", "kind": "IT",
     "note": "Small on-prem compute rack for LIMS/HPC edge"},
    {"id": "printer_label", "source": "research", "kind": "IT",
     "note": "Label / barcode printer station"},
    {"id": "hand_wash_sink", "source": "research", "kind": "safety",
     "note": "Secondary handwash sink at gowning"},
    {"id": "uv_crosslinker", "source": "research", "kind": "instrument",
     "note": "UV crosslinker cabinet"},
    {"id": "hybridization_oven", "source": "research", "kind": "instrument",
     "note": "Hybridization oven for blots/arrays"},
    # Batch 10 — overnight densify (histology / sterilize / flammables)
    {"id": "rocking_platform", "source": "research", "kind": "instrument",
     "note": "See-saw rocker for blots / staining"},
    {"id": "water_purification", "source": "research", "kind": "utility",
     "note": "Type I water polisher + carboy"},
    {"id": "autoclave_bench", "source": "research", "kind": "instrument",
     "note": "Benchtop autoclave / sterilizer"},
    {"id": "cryostat", "source": "research", "kind": "instrument",
     "note": "Cryostat for frozen sections"},
    {"id": "microtome", "source": "research", "kind": "instrument",
     "note": "Rotary microtome"},
    {"id": "slide_stainer", "source": "research", "kind": "instrument",
     "note": "Automated slide stainer"},
    {"id": "coverslipper", "source": "research", "kind": "instrument",
     "note": "Automated coverslipper"},
    {"id": "flammable_cabinet", "source": "research", "kind": "safety",
     "note": "Yellow flammable storage cabinet"},
    # Batch 11 — automated wet-lab heroes (prefer motorized / walk-away over manual)
    # Electrophoresis: TapeStation / QIAxcel / Femto Pulse ≫ slab gel (same rule as
    # electric pipette ≫ manual pipette).
    {"id": "tapestation_4200", "source": "vendor:Agilent", "kind": "instrument",
     "note": "4200 TapeStation (435×510×445 mm, 25.5 kg) — alias of tape_station body"},
    {"id": "tapestation_4150", "source": "vendor:Agilent", "kind": "instrument",
     "note": "4150 TapeStation 254×510×415 mm (1–16 samples) compact automated CE"},
    {"id": "tapestation_laptop", "source": "vendor:Agilent", "kind": "furniture",
     "note": "Bundled TapeStation control laptop (USB-B instrument link)"},
    {"id": "qiaxcel_connect", "source": "vendor:QIAGEN", "kind": "instrument",
     "note": "QIAxcel Connect 372×572×408 mm cartridge CE — 96 samples, prefilled gel"},
    {"id": "fragment_analyzer_5200", "source": "vendor:Agilent", "kind": "instrument",
     "note": "5200 Fragment Analyzer 36×51×61 cm parallel CE (12 samples)"},
    {"id": "femto_pulse", "source": "vendor:Agilent", "kind": "instrument",
     "note": "Femto Pulse HMW DNA/RNA capillary analyzer (101.6×61×86.4 cm)"},
    {"id": "proteoanalyzer", "source": "vendor:Agilent", "kind": "instrument",
     "note": "ProteoAnalyzer automated protein CE"},
    {"id": "bluepippin", "source": "photo:LSU", "kind": "instrument",
     "note": "Sage Science BluePippin automated DNA size selection (≫ manual gel cut)"},
    {"id": "qiacube_connect", "source": "vendor:QIAGEN", "kind": "instrument",
     "note": "QIAcube Connect automated spin-column extraction robot"},
    {"id": "screentape_cassette", "source": "vendor:Agilent", "kind": "consumable",
     "note": "Disposable ScreenTape device (16 lanes) — graspable load"},
    {"id": "echo_650", "source": "photo:MIT-HTS", "kind": "instrument",
     "note": "Labcyte/Beckman Echo 650 acoustic nanoliter dispenser"},
    {"id": "integra_assist_plus", "source": "photo:MIT-HTS", "kind": "instrument",
     "note": "INTEGRA ASSIST PLUS electronic pipette robot (walk-up automation)"},
    {"id": "biotek_el406", "source": "photo:CU-Anschutz", "kind": "instrument",
     "note": "BioTek EL406 / 405 washer-dispenser (HTS integrated)"},
    {"id": "biotek_multiflo", "source": "photo:CU-Anschutz", "kind": "instrument",
     "note": "BioTek MultiFlo FX bulk dispenser"},
    {"id": "plate_sealer_auto", "source": "photo:CU-Anschutz", "kind": "instrument",
     "note": "4titude / Brooks automated heat sealer"},
    {"id": "plate_peeler_auto", "source": "photo:CU-Anschutz", "kind": "instrument",
     "note": "Automated plate peeler for sealed SBS"},
    {"id": "liconic_stx_incubator", "source": "photo:CU-Anschutz", "kind": "instrument",
     "note": "Liconic STX220 robotic cell-culture incubator"},
    {"id": "plate_hotel_lpx", "source": "photo:CU-Anschutz", "kind": "furniture",
     "note": "Liconic LPX / HighRes AmbiStore plate hotel"},
    {"id": "cytation_biospa", "source": "photo:Tulane", "kind": "instrument",
     "note": "BioTek Cytation + BioSpa automated live-cell imager"},
    {"id": "incucyte_sx5", "source": "photo:Tulane", "kind": "instrument",
     "note": "Sartorius IncuCyte SX5 live-cell analysis"},
    {"id": "absolute_q_dpcr", "source": "photo:Tulane", "kind": "instrument",
     "note": "QuantStudio Absolute Q digital PCR"},
    {"id": "opentrons_flex", "source": "research", "kind": "instrument",
     "note": "Opentrons Flex liquid handler (deck + pipette mounts)"},
    {"id": "mosquito_xtal", "source": "photo:Tulane", "kind": "instrument",
     "note": "SPT Labtech mosquito crystal / HV liquid handler"},
    {"id": "chemidoc_mp", "source": "photo:Tulane", "kind": "instrument",
     "note": "Bio-Rad ChemiDoc MP (prefer over darkroom film for gels/blots)"},
    # Batch 12 — analytics / bioprocess densify
    {"id": "orbitrap_ms", "source": "research", "kind": "instrument",
     "note": "Orbitrap / Q-TOF mass spectrometer + LC stack"},
    {"id": "hplc_stack", "source": "research", "kind": "instrument",
     "note": "HPLC / UHPLC solvent rack + column oven"},
    {"id": "bioreactor_3l", "source": "research", "kind": "instrument",
     "note": "Benchtop stirred-tank bioreactor (3 L)"},
    {"id": "facs_aria", "source": "research", "kind": "instrument",
     "note": "Cell sorter / flow cytometer analyzer"},
    {"id": "nmr_console", "source": "research", "kind": "instrument",
     "note": "NMR console / magnet bay (stub silhouette)"},
    {"id": "plate_reader_synergy", "source": "research", "kind": "instrument",
     "note": "Multi-mode plate reader (Synergy / CLARIOstar class)"},
    {"id": "qPCR_qs5", "source": "research", "kind": "instrument",
     "note": "QuantStudio 5 real-time PCR"},
    {"id": "nanodrop_one", "source": "research", "kind": "instrument",
     "note": "NanoDrop One spectrophotometer"},
    {"id": "covaris_shearing", "source": "research", "kind": "instrument",
     "note": "Covaris focused-ultrasonicator for NGS"},
    {"id": "tape_station_4200", "source": "vendor:Agilent", "kind": "instrument",
     "note": "4200 TapeStation full size (batch 12 body)"},
    # Batch 13 — luxury core densify (finishes / glassware / lighting / hero detail)
    {"id": "epoxy_floor_finish", "source": "design", "kind": "finish",
     "note": "Seamless epoxy lab floor (replace wood checker look)"},
    {"id": "led_panel_ceiling", "source": "design", "kind": "lighting",
     "note": "Recessed LED panel grid + warm task spots"},
    {"id": "under_cabinet_led", "source": "design", "kind": "lighting",
     "note": "Under-shelf LED strips on island / molbio benches"},
    {"id": "hepa_ceiling_box", "source": "design", "kind": "hvac",
     "note": "Ceiling HEPA / laminar supply boxes"},
    {"id": "glassware_tree", "source": "design", "kind": "consumable",
     "note": "Drying tree + volumetric flasks with colored reagents"},
    {"id": "pipette_carousel_luxury", "source": "design", "kind": "tool",
     "note": "Full electronic pipette carousel + tip tower row"},
    {"id": "dual_monitor_arm", "source": "design", "kind": "furniture",
     "note": "Dual monitor + keyboard tray at write-up desk"},
    {"id": "gas_manifold_lux", "source": "design", "kind": "utility",
     "note": "Wall gas manifold with dual regulators + hose drops"},
    {"id": "glass_door_fridge_vials", "source": "design", "kind": "cold",
     "note": "Glass-door lab fridge with visible cryovial racks"},
    {"id": "cable_tray_overhead", "source": "design", "kind": "utility",
     "note": "Overhead cable tray along main aisle"},
    # Batch 14 — experimental workflow densify (hands-on stations)
    {"id": "pcr_setup_station", "source": "design", "kind": "workflow",
     "note": "PCR prep: ice bucket, strip tubes, master-mix rack, cold block"},
    {"id": "gel_run_station", "source": "design", "kind": "workflow",
     "note": "Agarose gel tank + comb + power supply + buffer bottles"},
    {"id": "cell_prep_cart", "source": "design", "kind": "workflow",
     "note": "Media bottles, serological pipettes, aspirator flask"},
    {"id": "sample_prep_clutter", "source": "design", "kind": "workflow",
     "note": "Microfuge tubes in ice, vortex pad, timer, marker cup"},
    {"id": "biohazard_waste_trio", "source": "design", "kind": "safety",
     "note": "Biohazard bag bin + sharps + tip-eject waste"},
    {"id": "stir_hotplate_beaker", "source": "design", "kind": "instrument",
     "note": "Magnetic stirrer/hotplate with stirring beaker"},
    {"id": "water_bath_open", "source": "design", "kind": "instrument",
     "note": "Open water bath with floating tube rack"},
    {"id": "ln2_dewar_bench", "source": "design", "kind": "cold",
     "note": "Bench LN2 dewar + cryoglove pair"},
    {"id": "label_printer_station", "source": "design", "kind": "IT",
     "note": "Tube label printer + barcode scanner gun"},
    {"id": "sds_page_rig", "source": "design", "kind": "workflow",
     "note": "Mini-PROTEAN tank + power pack + gel cassettes"},
    # Batch 15 — TC / cold / automation experiment densify
    {"id": "tc_flask_dish_stacks", "source": "design", "kind": "consumable",
     "note": "T75/T25 flask stacks + multiwell dish towers by incubator"},
    {"id": "passage_reagent_cart", "source": "design", "kind": "workflow",
     "note": "Trypsin/PBS/FBS bottles + serological aid on TC cart"},
    {"id": "co2_cylinder_bank", "source": "design", "kind": "utility",
     "note": "Twin CO2 cylinders with dual-stage regulators for incubators"},
    {"id": "cryovial_box_farm", "source": "design", "kind": "cold",
     "note": "Dense cryobox grid + Mr. Frosty containers near ULT"},
    {"id": "hamilton_deck_clutter", "source": "design", "kind": "automation",
     "note": "Tip racks, reservoirs, deep-well plates on STAR deck"},
    {"id": "hypoxia_glovebox", "source": "design", "kind": "instrument",
     "note": "Hypoxia workstation with glove ports + O2 panel"},
    {"id": "cell_spin_benchtop", "source": "design", "kind": "instrument",
     "note": "Swing-bucket clinical centrifuge for 15/50 mL"},
    {"id": "mycoplasma_kit_station", "source": "design", "kind": "qc",
     "note": "Mycoplasma PCR kit + positive-control rack"},
    # Batch 16 — NGS library prep + chemistry hood densify
    {"id": "ngs_library_prep_bench", "source": "design", "kind": "workflow",
     "note": "Library prep: magnetic rack, AMPure, indices, 96-well PCR plate"},
    {"id": "miseq_reagent_cartridge", "source": "design", "kind": "consumable",
     "note": "MiSeq reagent cartridge + PR2 bottle + flow cell sleeve"},
    {"id": "qpcr_plate_setup", "source": "design", "kind": "workflow",
     "note": "qPCR plate + optical film + master-mix aliquot rack"},
    {"id": "fume_hood_chemistry", "source": "design", "kind": "workflow",
     "note": "Hood interior: round-bottom flask, condenser, stir bar, waste jar"},
    {"id": "solvent_squirt_bottles", "source": "design", "kind": "consumable",
     "note": "EtOH/IPA/dH2O wash bottles on bench"},
    {"id": "spyogen_storage_rack", "source": "design", "kind": "cold",
     "note": "Enzyme freezer box rack + ice block for enzymes"},
    # Batch 17 — plate hotel / sample logistics densify
    {"id": "ambient_plate_hotel", "source": "design", "kind": "automation",
     "note": "Ambient plate hotel tower with SBS slots filled"},
    {"id": "incubated_plate_hotel", "source": "design", "kind": "automation",
     "note": "37C plate hotel with glass door + occupied slots"},
    {"id": "sample_dropoff_rack", "source": "design", "kind": "workflow",
     "note": "Barcode sample drop-off rack + cooler bag"},
    {"id": "liquid_handler_tips_waste", "source": "design", "kind": "automation",
     "note": "Tip waste chute + nested tip-box pallet"},
    {"id": "benchtop_robot_arm", "source": "design", "kind": "automation",
     "note": "Simple 4-DOF bench robot over plate deck"},
    # Batch 18 — physics layer (装飾→物理) + instrument cabling start
    {"id": "phys_sbs_plate", "source": "design", "kind": "physics",
     "note": "Freejoint SBS plate on island (mass, grasp site)"},
    {"id": "phys_tip_box", "source": "design", "kind": "physics",
     "note": "Freejoint tip box + kimwipe + EtOH on island"},
    {"id": "phys_tube_rack", "source": "design", "kind": "physics",
     "note": "Freejoint filled tube rack + ice pan"},
    {"id": "phys_pipette_loose", "source": "design", "kind": "physics",
     "note": "Freejoint P200 pipette with grasp site"},
    {"id": "phys_cryobox", "source": "design", "kind": "physics",
     "note": "Freejoint cryobox on cold alley bench"},
    {"id": "cable_loom_core", "source": "design", "kind": "cabling",
     "note": "Power/data cable looms on thermocycler, gel doc, incubator, centrifuge"},
    # Batch 19 — expand physics to TC/molbio + more cabling
    {"id": "phys_tc_media_bottle", "source": "design", "kind": "physics",
     "note": "Freejoint media / trypsin bottles on TC cart"},
    {"id": "phys_falcon_rack", "source": "design", "kind": "physics",
     "note": "Freejoint 50 mL Falcon rack near refrigerated centrifuge"},
    {"id": "phys_multichannel", "source": "design", "kind": "physics",
     "note": "Freejoint 8-channel pipette + reservoir"},
    {"id": "phys_gel_cassette", "source": "design", "kind": "physics",
     "note": "Freejoint gel cassette near SDS-PAGE"},
    {"id": "cable_loom_imaging", "source": "design", "kind": "cabling",
     "note": "Cables on confocal, MiSeq, NovaSeq, qPCR, balance"},
]

# When False, overnight spiral sprawl is omitted from the compiled showcase scene
# so the camera can read the dense core lab instead of outer warehouse rings.
SHOW_OVERNIGHT_SPRAWL = False
# Core densify overnight (装飾→物理→配線) stays ON for morning growth.
SHOW_CORE_OVERNIGHT = True

# Public photo / facility refs used to drive batch 4 geometry (not redistributed).
PHOTO_SOURCES: list[dict[str, str]] = [
    {"id": "commons_bsc_uv", "url": "https://commons.wikimedia.org/wiki/File:UV_Sterilisation.jpg",
     "use": "UV bar + tips inside BSC"},
    {"id": "commons_co2", "url": "https://commons.wikimedia.org/wiki/File:CO2_Incubator_in_Microbiology.jpg",
     "use": "incubator door/display silhouette"},
    {"id": "commons_wetlab_spb", "url": "https://commons.wikimedia.org/wiki/File:Labs_at_the_Theodosius_Dobzhansky_Center_for_Genome_Bioinformatics.jpg",
     "use": "open wet-lab bench density"},
    {"id": "umass_ccf", "url": "https://www.umass.edu/ials/core-facilities/cell-culture",
     "use": "2× BSC, Heracell VIOS, Countess, LN2"},
    {"id": "cornell_innovation", "url": "https://www.vet.cornell.edu/departments-centers-and-institutes/clinical-sciences/about-our-department/innovation-lab",
     "use": "isolated TC room + equipment list"},
    {"id": "umn_tc_sop", "url": "https://itdd.umn.edu/scientific-services/high-throughput-screening-services/facilities/tissue-culture-room",
     "use": "aspirator, bead bath, left/right BSC workflow"},
    {"id": "skouta_tour", "url": "https://skoutalab.chem.umass.edu/lab-tour/",
     "use": "drying rack, gas tanks, ice machine"},
    {"id": "agilent_tapestation", "url": "https://www.agilent.com/en/product/automated-electrophoresis",
     "use": "TapeStation / Fragment Analyzer / Femto Pulse / ProteoAnalyzer dims"},
    {"id": "agilent_tapestation_siteprep", "url": "https://www.agilent.com/cs/library/sitepreparationchecklists/TapeStation%20Site%20Preparation%20Checklist.pdf",
     "use": "4150/4200 TapeStation W×D×H + lid clearance 25 cm"},
    {"id": "agilent_fa_5200", "url": "https://www.agilent.com/en/product/automated-electrophoresis/fragment-analyzer-systems/fragment-analyzer-systems/5200-fragment-analyzer-system-365720",
     "use": "5200 Fragment Analyzer 36×51×61 cm"},
    {"id": "qiagen_qiaxcel", "url": "https://www.qiagen.com/us/products/instruments-and-automation/quality-control-fragment-analysis/qiaxcel-connect-system",
     "use": "QIAxcel Connect cartridge CE 37.2×57.2×40.8 cm"},
    {"id": "mit_hts_instrumentation", "url": "https://ki-sbc.mit.edu/high-throughput-sciences/instrumentation",
     "use": "Echo 650, ASSIST Plus, Tecan Evo, Liconic, plate hotel"},
    {"id": "cu_anschutz_hts", "url": "https://medschool.cuanschutz.edu/colorado-cancer-center/research/shared-resources/drug-discovery-and-development/hts-hcs-discovery",
     "use": "Explorer G3: Janus, EL406, MultiFlo, STX220, plate sealer"},
    {"id": "illinois_htsf", "url": "https://cancer.illinois.edu/upgraded-high-throughput-screening-facility-to-accelerate-cancer-drug-discovery/",
     "use": "acoustic LH, incubators, centrifuge, ambient hotel"},
    {"id": "tulane_sif", "url": "https://medicine.tulane.edu/biochemistry-molecular-biology/core-facilities",
     "use": "Cytation+BioSpa, IncuCyte, Absolute Q, ChemiDoc, mosquito"},
    {"id": "vdc_flyer", "url": "https://massbioportalimages.blob.core.windows.net/massbioportalimages/be41bb3ae842ef118409000d3a3368da/Wet%20Lab%20Flyer%20%202024.pdf",
     "use": "mobile benches, undercounter fridge/freezer, RO/DI"},
    {"id": "fredonia_mol", "url": "https://www.fredonia.edu/academics/colleges-schools/college-liberal-arts-sciences/biology/facilities-mol",
     "use": "confocal SP8, Guava flow, cryostat, ultracentrifuge"},
    {"id": "berkeley_ctaf", "url": "https://vcresearch.berkeley.edu/facilities/qb3-cell-and-tissue-analysis-facility-ctaf",
     "use": "Attune flow, confocal, cryostat, hypoxia, Seahorse"},
    {"id": "uw_gs_shared", "url": "https://www.gs.washington.edu/wp-content/uploads/2026/02/shared_resources.pdf",
     "use": "freezer farms N028, autoclave, glasswash, Aria sorter"},
    {"id": "limr_booklet", "url": "https://www.mainlinehealth.org/-/media/files/pdf/basic-content/research/limr/research-facilities-booklet.pdf",
     "use": "cryogenics core, FACS, dry ice bins, desk bay"},
    {"id": "fau_cmbb", "url": "https://dev3.fau.edu/science/research/cmbb/core-facility/",
     "use": "HPLC/FPLC, darkroom, cold room, MALDI, bioreactor"},
    {"id": "yale_ycga", "url": "https://research.yale.edu/index%2ephp/documents/ycga-facilities-resources",
     "use": "NovaSeq/MiSeq, walk-in cold room, Covaris, Hamilton"},
    {"id": "lsu_genomics_tour", "url": "https://genomics.lsu.edu/images/genomics/gc-photo-tour_04Dec2025.pdf",
     "use": "3130xl, BluePippin, drop-off fridge, Typhoon, sonication"},
    {"id": "gsu_psc", "url": "https://biotech.gsu.edu/core_facility/InstrumentationRooms_PSC.html",
     "use": "dark room X-Omat, cold room AKTA, Sanger"},
]


def _vis(rgba: str, contype: int = 0, conaffinity: int = 0) -> str:
    return f'rgba="{rgba}" contype="{contype}" conaffinity="{conaffinity}"'


def _phys(rgba: str, mass: float) -> str:
    """Colliding, massive geom for freejoint consumables (装飾→物理)."""
    return (
        f'rgba="{rgba}" mass="{mass}" friction="1.2 0.1 0.01" '
        f'contype="1" conaffinity="1"'
    )


def _island_xml() -> str:
    """Central clinical island (img1)."""
    parts = [
        '    <!-- ===== Clinical island (img1) ===== -->',
        '    <body name="central_island" pos="0.0 0.0 0.45">',
        f'      <geom name="island_top" type="box" size="0.90 0.40 0.02" {_vis("0.12 0.12 0.14 1" ,1,1)}/>',
        f'      <geom name="island_edge" type="box" size="0.92 0.42 0.008" pos="0 0 -0.01" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom name="island_base" type="box" size="0.88 0.38 0.42" pos="0 0 -0.44" {_vis("0.78 0.80 0.82 1",1,1)}/>',
        f'      <geom name="island_kick" type="box" size="0.88 0.02 0.06" pos="0 -0.38 -0.78" {_vis("0.35 0.38 0.42 1")}/>',
    ]
    for i, x in enumerate((-0.50, 0.0, 0.50)):
        z = -0.12 - i * 0.18
        parts.append(
            f'      <geom name="island_drawer_{i}" type="box" size="0.26 0.02 0.07" '
            f'pos="{x:.2f} -0.38 {z:.2f}" {_vis("0.70 0.72 0.75 1")}/>'
        )
        parts.append(
            f'      <geom name="island_handle_{i}" type="box" size="0.06 0.01 0.008" '
            f'pos="{x:.2f} -0.40 {z:.2f}" {_vis("0.88 0.90 0.92 1")}/>'
        )
    # Overhead frame + glass shelves
    parts += [
        f'      <geom name="shelf_post_l" type="cylinder" size="0.015 0.55" pos="-0.75 0 0.55" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom name="shelf_post_r" type="cylinder" size="0.015 0.55" pos=" 0.75 0 0.55" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom name="glass_shelf_0" type="box" size="0.78 0.28 0.008" pos="0 0 0.35" {_vis("0.75 0.88 0.95 0.35")}/>',
        f'      <geom name="glass_shelf_1" type="box" size="0.78 0.28 0.008" pos="0 0 0.70" {_vis("0.75 0.88 0.95 0.35")}/>',
        f'      <geom name="under_shelf_light" type="box" size="0.70 0.04 0.008" pos="0 0 0.32" {_vis("1.0 0.96 0.75 1")}/>',
        '      <light name="island_under" pos="0 0 0.30" dir="0 0 -1" diffuse="0.9 0.9 0.75"/>',
    ]
    # Glassware row on lower glass shelf
    for i, x in enumerate((-0.55, -0.35, -0.15, 0.05, 0.25, 0.45)):
        h = 0.06 + (i % 3) * 0.015
        liquid = "0.25 0.45 0.85 0.55" if i % 2 == 0 else "0.85 0.90 0.95 0.25"
        parts.append(
            f'      <geom name="flask_{i}" type="cylinder" size="0.028 {h:.3f}" '
            f'pos="{x:.2f} 0.05 {0.35 + 0.008 + h:.3f}" {_vis(liquid)}/>'
        )
        parts.append(
            f'      <geom name="flask_rim_{i}" type="cylinder" size="0.030 0.006" '
            f'pos="{x:.2f} 0.05 {0.35 + 0.008 + 2 * h:.3f}" {_vis("0.9 0.92 0.95 0.5")}/>'
        )
    # Red-cap vials + white boxes
    for i, x in enumerate((-0.50, -0.40, -0.30, -0.20, -0.10, 0.0, 0.10, 0.20)):
        parts.append(
            f'      <geom name="vial_{i}" type="cylinder" size="0.008 0.025" '
            f'pos="{x:.2f} -0.12 0.385" {_vis("0.85 0.90 0.95 0.6")}/>'
        )
        parts.append(
            f'      <geom name="vial_cap_{i}" type="cylinder" size="0.009 0.006" '
            f'pos="{x:.2f} -0.12 0.416" {_vis("0.85 0.15 0.15 1")}/>'
        )
    for i, x in enumerate((0.40, 0.60)):
        parts.append(
            f'      <geom name="storage_box_{i}" type="box" size="0.06 0.05 0.04" '
            f'pos="{x:.2f} -0.10 0.40" {_vis("0.95 0.95 0.96 1")}/>'
        )
    # Bench-top: microscope, monitor, keyboard, blue tube rack
    parts += [
        f'      <geom name="compound_scope_base" type="box" size="0.10 0.08 0.02" pos="-0.55 -0.05 0.04" {_vis("0.15 0.15 0.18 1",1,1)}/>',
        f'      <geom name="compound_scope_arm" type="cylinder" size="0.02 0.12" pos="-0.55 -0.05 0.16" {_vis("0.92 0.92 0.94 1")}/>',
        f'      <geom name="compound_scope_head" type="box" size="0.06 0.04 0.03" pos="-0.55 -0.02 0.28" {_vis("0.12 0.12 0.14 1")}/>',
        f'      <geom name="compound_scope_eyepiece" type="cylinder" size="0.015 0.04" pos="-0.55 0.04 0.30" euler="1.2 0 0" {_vis("0.2 0.2 0.22 1")}/>',
        f'      <geom name="monitor_island" type="box" size="0.22 0.01 0.14" pos="0.05 -0.18 0.18" {_vis("0.08 0.10 0.14 1",1,1)}/>',
        f'      <geom name="monitor_island_screen" type="box" size="0.20 0.005 0.12" pos="0.05 -0.17 0.18" {_vis("0.25 0.55 0.75 1")}/>',
        f'      <geom name="keyboard" type="box" size="0.14 0.05 0.008" pos="0.05 0.05 0.03" {_vis("0.12 0.12 0.14 1")}/>',
        f'      <geom name="mouse" type="box" size="0.03 0.05 0.012" pos="0.22 0.05 0.03" {_vis("0.12 0.12 0.14 1")}/>',
        f'      <geom name="blue_tube_rack" type="box" size="0.10 0.06 0.025" pos="0.55 0.05 0.045" {_vis("0.15 0.40 0.80 1",1,1)}/>',
    ]
    for i in range(12):
        row, col = divmod(i, 6)
        tx = 0.55 - 0.075 + col * 0.03
        ty = 0.05 - 0.03 + row * 0.04
        parts.append(
            f'      <geom name="tube_{i}" type="cylinder" size="0.006 0.045" '
            f'pos="{tx:.3f} {ty:.3f} 0.09" {_vis("0.75 0.88 0.95 0.45")}/>'
        )
    parts.append("    </body>")
    return "\n".join(parts)


def _workstations_xml() -> str:
    """Left/right desks, stools, drawers, PC (img1)."""
    lines = ['    <!-- ===== Side workstations (img1) ===== -->']
    # Left desk + cart
    lines += [
        '    <body name="desk_left" pos="-2.0 1.2 0.38">',
        f'      <geom type="box" size="0.55 0.35 0.02" {_vis("0.94 0.94 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.04 0.36" pos="-0.45 -0.28 -0.38" {_vis("0.85 0.85 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.04 0.36" pos=" 0.45 -0.28 -0.38" {_vis("0.85 0.85 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.04 0.36" pos="-0.45  0.28 -0.38" {_vis("0.85 0.85 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.04 0.36" pos=" 0.45  0.28 -0.38" {_vis("0.85 0.85 0.88 1",1,1)}/>',
        f'      <geom name="monitor_left" type="box" size="0.20 0.01 0.13" pos="0 -0.20 0.16" {_vis("0.08 0.10 0.14 1")}/>',
        f'      <geom name="monitor_left_screen" type="box" size="0.18 0.005 0.11" pos="0 -0.19 0.16" {_vis("0.20 0.45 0.70 1")}/>',
        "    </body>",
        '    <body name="mobile_cart" pos="-2.0 0.55 0.35">',
        f'      <geom type="box" size="0.22 0.20 0.32" {_vis("0.92 0.92 0.94 1",1,1)}/>',
        f'      <geom type="box" size="0.18 0.01 0.06" pos="0 -0.21 0.10" {_vis("0.85 0.85 0.88 1")}/>',
        f'      <geom type="box" size="0.08 0.08 0.06" pos="0.05 0 0.38" {_vis("0.55 0.62 0.70 1")}/>',
        "    </body>",
        # Right desk + pedestal + PC + reagent shelf
        '    <body name="desk_right" pos="2.0 1.2 0.38">',
        f'      <geom type="box" size="0.55 0.35 0.02" {_vis("0.94 0.94 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.04 0.36" pos="-0.45 -0.28 -0.38" {_vis("0.85 0.85 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.04 0.36" pos=" 0.45 -0.28 -0.38" {_vis("0.85 0.85 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.04 0.36" pos="-0.45  0.28 -0.38" {_vis("0.85 0.85 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.04 0.36" pos=" 0.45  0.28 -0.38" {_vis("0.85 0.85 0.88 1",1,1)}/>',
        f'      <geom name="monitor_right" type="box" size="0.20 0.01 0.13" pos="0 -0.20 0.16" {_vis("0.08 0.10 0.14 1")}/>',
        f'      <geom name="pc_tower" type="box" size="0.10 0.22 0.20" pos="-0.35 0.05 -0.22" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        "    </body>",
        '    <body name="pedestal_drawers" pos="2.7 1.2 0.40">',
        f'      <geom type="box" size="0.22 0.28 0.40" {_vis("0.93 0.93 0.95 1",1,1)}/>',
    ]
    for i in range(5):
        z = 0.28 - i * 0.14
        lines.append(
            f'      <geom name="ped_drawer_{i}" type="box" size="0.20 0.01 0.05" '
            f'pos="0 -0.29 {z:.2f}" {_vis("0.88 0.88 0.90 1")}/>'
        )
    lines += [
        "    </body>",
        '    <body name="reagent_shelf_wall" pos="2.0 1.55 1.15">',
        f'      <geom type="box" size="0.50 0.12 0.015" {_vis("0.82 0.83 0.85 1",1,1)}/>',
    ]
    for i, rgba in enumerate((
        "0.35 0.20 0.10 1", "0.40 0.25 0.12 1", "0.75 0.88 0.95 0.5",
        "0.30 0.18 0.08 1", "0.80 0.85 0.90 0.5", "0.45 0.22 0.10 1",
    )):
        x = -0.40 + i * 0.15
        lines.append(
            f'      <geom name="amber_bottle_{i}" type="cylinder" size="0.025 0.08" '
            f'pos="{x:.2f} 0 0.10" {_vis(rgba)}/>'
        )
    lines.append("    </body>")
    # White stools
    for name, xy in (("stool_white_0", (-0.6, -0.85)), ("stool_white_1", (0.7, -0.90))):
        x, y = xy
        lines += [
            f'    <body name="{name}" pos="{x} {y} 0.35">',
            f'      <geom type="cylinder" size="0.16 0.025" {_vis("0.95 0.95 0.96 1",1,1)}/>',
            f'      <geom type="cylinder" size="0.03 0.28" pos="0 0 -0.28" {_vis("0.70 0.72 0.75 1",1,1)}/>',
            f'      <geom type="cylinder" size="0.18 0.01" pos="0 0 -0.55" {_vis("0.25 0.25 0.28 1")}/>',
            "    </body>",
        ]
    return "\n".join(lines)


def _teaching_bay_xml() -> str:
    """Organism / teaching bay (img2)."""
    lines = [
        '    <!-- ===== Teaching / organism bay (img2) ===== -->',
        '    <body name="black_bench_0" pos="-1.5 -2.2 0.45">',
        f'      <geom type="box" size="1.10 0.40 0.03" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        f'      <geom type="box" size="1.05 0.35 0.40" pos="0 0 -0.43" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        "    </body>",
        '    <body name="black_bench_1" pos="1.2 -2.2 0.45">',
        f'      <geom type="box" size="1.10 0.40 0.03" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        f'      <geom type="box" size="1.05 0.35 0.40" pos="0 0 -0.43" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        "    </body>",
    ]
    # Wire shelving + aquaria + plants + jars + birds
    # Body origin at mid-height; posts go to floor (z≈0) so shelves don't look floating.
    lines += [
        '    <body name="wire_shelf_0" pos="-2.6 -2.0 0.95">',
        f'      <geom name="ws0_post_fl" type="cylinder" size="0.02 0.95" pos="-0.40 -0.25 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
        f'      <geom name="ws0_post_fr" type="cylinder" size="0.02 0.95" pos=" 0.40 -0.25 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
        f'      <geom name="ws0_post_bl" type="cylinder" size="0.02 0.95" pos="-0.40  0.25 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
        f'      <geom name="ws0_post_br" type="cylinder" size="0.02 0.95" pos=" 0.40  0.25 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
        f'      <geom type="box" size="0.45 0.30 0.015" pos="0 0 -0.70" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.45 0.30 0.015" pos="0 0 -0.25" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.45 0.30 0.015" pos="0 0 0.20" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.45 0.30 0.015" pos="0 0 0.65" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom name="aquarium_0" type="box" size="0.28 0.18 0.16" pos="0 0 -0.52" {_vis("0.20 0.55 0.85 0.35",1,1)}/>',
        f'      <light name="actinic_0" pos="0 0 -0.35" dir="0 0 -1" diffuse="0.2 0.45 0.9"/>',
    ]
    for i in range(6):
        x = -0.25 + i * 0.10
        lines.append(
            f'      <geom name="specimen_jar_{i}" type="cylinder" size="0.035 0.07" '
            f'pos="{x:.2f} 0 0.29" {_vis("0.70 0.80 0.75 0.45")}/>'
        )
    lines += [
        f'      <geom name="bird_0" type="ellipsoid" size="0.08 0.04 0.05" pos="-0.15 0 0.75" {_vis("0.45 0.32 0.18 1")}/>',
        f'      <geom name="bird_1" type="ellipsoid" size="0.07 0.035 0.045" pos="0.18 0 0.75" {_vis("0.35 0.28 0.20 1")}/>',
        "    </body>",
        '    <body name="wire_shelf_1" pos="2.6 -2.0 0.95">',
        f'      <geom name="ws1_post_fl" type="cylinder" size="0.02 0.95" pos="-0.40 -0.25 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
        f'      <geom name="ws1_post_fr" type="cylinder" size="0.02 0.95" pos=" 0.40 -0.25 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
        f'      <geom name="ws1_post_bl" type="cylinder" size="0.02 0.95" pos="-0.40  0.25 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
        f'      <geom name="ws1_post_br" type="cylinder" size="0.02 0.95" pos=" 0.40  0.25 0" {_vis("0.70 0.73 0.78 1",1,1)}/>',
        f'      <geom type="box" size="0.45 0.30 0.015" pos="0 0 -0.70" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.45 0.30 0.015" pos="0 0 -0.25" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.45 0.30 0.015" pos="0 0 0.20" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom name="aquarium_1" type="box" size="0.30 0.18 0.15" pos="0 0 -0.52" {_vis("0.25 0.55 0.40 0.40",1,1)}/>',
        f'      <geom name="grow_light" type="box" size="0.35 0.04 0.015" pos="0 0 0.05" {_vis("0.75 0.25 0.85 1")}/>',
        f'      <light name="grow_led" pos="0 0 0.0" dir="0 0 -1" diffuse="0.7 0.2 0.8"/>',
    ]
    for i, x in enumerate((-0.25, -0.05, 0.15, 0.30)):
        lines += [
            f'      <geom name="pot_{i}" type="cylinder" size="0.05 0.05" pos="{x:.2f} 0 -0.63" {_vis("0.70 0.40 0.22 1")}/>',
            f'      <geom name="plant_{i}" type="ellipsoid" size="0.06 0.06 0.08" pos="{x:.2f} 0 -0.52" {_vis("0.25 0.55 0.28 1")}/>',
        ]
    lines.append("    </body>")
    # Skeletons (simplified articulated look)
    for i, x in enumerate((-3.2, -2.9)):
        lines += [
            f'    <body name="skeleton_{i}" pos="{x} -0.5 0.95">',
            f'      <geom type="cylinder" size="0.04 0.25" {_vis("0.92 0.92 0.90 1",1,1)}/>',  # torso
            f'      <geom type="sphere" size="0.08" pos="0 0 0.35" {_vis("0.94 0.94 0.92 1")}/>',
            f'      <geom type="cylinder" size="0.025 0.30" pos="-0.08 0 -0.55" {_vis("0.92 0.92 0.90 1")}/>',
            f'      <geom type="cylinder" size="0.025 0.30" pos=" 0.08 0 -0.55" {_vis("0.92 0.92 0.90 1")}/>',
            f'      <geom type="cylinder" size="0.02 0.28" pos="-0.18 0 0.05" euler="0 0 0.6" {_vis("0.92 0.92 0.90 1")}/>',
            f'      <geom type="cylinder" size="0.02 0.28" pos=" 0.18 0 0.05" euler="0 0 -0.6" {_vis("0.92 0.92 0.90 1")}/>',
            "    </body>",
        ]
    # Fume hood
    lines += [
        '    <body name="fume_hood" pos="3.2 -2.0 0.95">',
        f'      <geom name="hood_shell" type="box" size="0.90 0.45 0.70" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom name="hood_sash" type="box" size="0.85 0.01 0.35" pos="0 -0.46 0.10" {_vis("0.55 0.75 0.90 0.35")}/>',
        f'      <geom name="hood_work" type="box" size="0.85 0.40 0.02" pos="0 0 -0.55" {_vis("0.70 0.72 0.74 1",1,1)}/>',
        f'      <geom name="hood_panel" type="box" size="0.15 0.02 0.08" pos="0.55 -0.48 0.55" {_vis("0.15 0.18 0.22 1")}/>',
        f'      <geom name="hood_sticker" type="box" size="0.06 0.005 0.06" pos="-0.60 -0.48 0.40" {_vis("0.95 0.75 0.10 1")}/>',
        "    </body>",
        # iMac stand
        '    <body name="imac_stand" pos="0.0 -2.0 0.70">',
        f'      <geom type="cylinder" size="0.04 0.35" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.22 0.01 0.16" pos="0 -0.05 0.40" {_vis("0.75 0.78 0.80 1")}/>',
        f'      <geom type="box" size="0.20 0.005 0.14" pos="0 -0.04 0.40" {_vis("0.15 0.35 0.55 1")}/>',
        "    </body>",
        # Black stools with footrest
        '    <body name="stool_black_0" pos="-0.8 -1.6 0.35">',
        f'      <geom type="cylinder" size="0.15 0.025" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.03 0.28" pos="0 0 -0.28" {_vis("0.25 0.25 0.28 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.14 0.008" pos="0 0 -0.35" {_vis("0.20 0.20 0.22 1")}/>',
        "    </body>",
        '    <body name="stool_black_1" pos="0.6 -1.55 0.35">',
        f'      <geom type="cylinder" size="0.15 0.025" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.03 0.28" pos="0 0 -0.28" {_vis("0.25 0.25 0.28 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.14 0.008" pos="0 0 -0.35" {_vis("0.20 0.20 0.22 1")}/>',
        "    </body>",
        # Power reels + waste
        '    <body name="power_reel_0" pos="-1.0 0.0 2.35">',
        f'      <geom type="cylinder" size="0.08 0.04" euler="1.57 0 0" {_vis("0.85 0.15 0.12 1")}/>',
        "    </body>",
        '    <body name="power_reel_1" pos="1.2 0.0 2.35">',
        f'      <geom type="cylinder" size="0.08 0.04" euler="1.57 0 0" {_vis("0.85 0.15 0.12 1")}/>',
        "    </body>",
        '    <body name="hazard_waste_bin" pos="2.4 -1.4 0.18">',
        f'      <geom type="cylinder" size="0.12 0.18" {_vis("0.85 0.12 0.10 1",1,1)}/>',
        f'      <geom type="box" size="0.06 0.005 0.05" pos="0 -0.12 0.05" {_vis("0.95 0.85 0.10 1")}/>',
        "    </body>",
        # Ceiling ducts / projector / pillars
        f'    <geom name="duct_0" type="box" size="2.5 0.20 0.12" pos="0 0.5 2.55" {_vis("0.92 0.92 0.94 1")}/>',
        f'    <geom name="duct_1" type="box" size="0.20 2.0 0.12" pos="-1.5 -0.5 2.55" {_vis("0.92 0.92 0.94 1")}/>',
        f'    <geom name="projector" type="box" size="0.15 0.10 0.06" pos="0.2 0.3 2.35" {_vis("0.85 0.85 0.88 1")}/>',
        f'    <geom name="pillar_0" type="box" size="0.15 0.15 1.20" pos="-1.8 0.8 1.20" {_vis("0.94 0.94 0.95 1",1,1)}/>',
        f'    <geom name="pillar_1" type="box" size="0.15 0.15 1.20" pos=" 1.8 0.8 1.20" {_vis("0.94 0.94 0.95 1",1,1)}/>',
    ]
    return "\n".join(lines)


def _culture_bay_xml() -> str:
    """Inverted microscope + pipetting props (img3+img4)."""
    lines = [
        '    <!-- ===== Cell-culture / pipetting bay (img3+img4) ===== -->',
        '    <body name="culture_bench" pos="0.0 2.2 0.42">',
        f'      <geom type="box" size="1.20 0.45 0.02" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="1.15 0.40 0.40" pos="0 0 -0.42" {_vis("0.72 0.74 0.78 1",1,1)}/>',
        # Inverted microscope
        f'      <geom name="inv_scope_base" type="box" size="0.18 0.14 0.04" pos="-0.45 0 0.06" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom name="inv_scope_stage" type="box" size="0.12 0.10 0.01" pos="-0.45 0 0.18" {_vis("0.35 0.38 0.42 1")}/>',
        f'      <geom name="inv_scope_objectives" type="cylinder" size="0.04 0.05" pos="-0.45 0 0.12" {_vis("0.20 0.22 0.25 1")}/>',
        f'      <geom name="inv_scope_column" type="cylinder" size="0.03 0.18" pos="-0.45 0.10 0.30" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom name="inv_scope_condenser" type="cylinder" size="0.05 0.04" pos="-0.45 0 0.42" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom name="inv_scope_eyepiece" type="cylinder" size="0.02 0.05" pos="-0.45 -0.12 0.28" euler="0.9 0 0" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <light name="scope_lamp" pos="-0.45 0 0.48" dir="0 0 -1" diffuse="0.95 0.95 0.85"/>',
        # Culture flask on stage
        f'      <geom name="culture_flask" type="box" size="0.04 0.025 0.012" pos="-0.45 0 0.20" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'      <geom name="culture_media" type="box" size="0.035 0.020 0.004" pos="-0.45 0 0.195" {_vis("0.90 0.35 0.40 0.7")}/>',
        f'      <geom name="culture_cap" type="cylinder" size="0.012 0.01" pos="-0.40 0.03 0.22" euler="0.4 0 0.5" {_vis("0.15 0.45 0.85 1")}/>',
        # Mini centrifuge
        f'      <geom name="mini_cent_body" type="cylinder" size="0.09 0.07" pos="0.15 0.10 0.09" {_vis("0.95 0.95 0.96 1",1,1)}/>',
        f'      <geom name="mini_cent_lid" type="cylinder" size="0.085 0.012" pos="0.15 0.10 0.17" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom name="mini_cent_lcd" type="box" size="0.04 0.01 0.02" pos="0.15 -0.02 0.08" {_vis("0.15 0.25 0.40 1")}/>',
        # Petri + tip clutter
        f'      <geom name="petri_dish" type="cylinder" size="0.045 0.008" pos="0.45 0.15 0.03" {_vis("0.85 0.90 0.95 0.40")}/>',
        f'      <geom name="petri_lid" type="cylinder" size="0.048 0.004" pos="0.55 0.05 0.02" {_vis("0.85 0.90 0.95 0.35")}/>',
        # Multichannel pipette (8 tips)
        f'      <geom name="mchannel_body" type="box" size="0.04 0.02 0.10" pos="0.55 -0.15 0.14" {_vis("0.90 0.90 0.92 1")}/>',
        f'      <geom name="mchannel_grip" type="cylinder" size="0.015 0.06" pos="0.55 -0.15 0.26" {_vis("0.55 0.58 0.62 1")}/>',
    ]
    for i in range(8):
        x = 0.55 - 0.028 + i * 0.008
        lines.append(
            f'      <geom name="mchannel_tip_{i}" type="cylinder" size="0.003 0.035" '
            f'pos="{x:.3f} -0.15 0.02" {_vis("0.85 0.88 0.90 0.55")}/>'
        )
        lines.append(
            f'      <geom name="mchannel_liquid_{i}" type="cylinder" size="0.0025 0.012" '
            f'pos="{x:.3f} -0.15 0.03" {_vis("0.90 0.30 0.40 0.8")}/>'
        )
    # Single pipette stand
    lines.append(
        f'      <geom name="pipette_stand" type="box" size="0.06 0.04 0.05" pos="0.20 -0.25 0.07" {_vis("0.25 0.28 0.32 1")}/>'
    )
    for i, rgba in enumerate(("0.15 0.55 0.85 1", "0.85 0.25 0.20 1", "0.95 0.75 0.15 1")):
        x = 0.20 - 0.03 + i * 0.03
        lines += [
            f'      <geom name="pipette_{i}" type="cylinder" size="0.008 0.14" pos="{x:.2f} -0.25 0.20" {_vis(rgba)}/>',
            f'      <geom name="pipette_tip_{i}" type="cylinder" size="0.004 0.03" pos="{x:.2f} -0.25 0.10" {_vis("0.9 0.9 0.85 1")}/>',
        ]
    lines += [
        f'      <geom name="etoh_bottle" type="cylinder" size="0.03 0.08" pos="-0.10 -0.25 0.10" {_vis("0.85 0.90 0.95 0.55")}/>',
        f'      <geom name="kimwipe" type="box" size="0.06 0.045 0.04" pos="-0.25 -0.25 0.06" {_vis("0.55 0.72 0.88 1")}/>',
        f'      <geom name="well_plate_pink" type="box" size="0.06385 0.04275 0.011" pos="0.35 -0.20 0.03" {_vis("0.55 0.75 0.55 1")}/>',
        f'      <geom name="well_plate_pink_fill" type="box" size="0.055 0.035 0.004" pos="0.35 -0.20 0.035" {_vis("0.90 0.35 0.45 0.7")}/>',
        # Background second microscope
        f'      <geom name="scope2_base" type="box" size="0.08 0.06 0.02" pos="0.85 0.20 0.04" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom name="scope2_arm" type="cylinder" size="0.015 0.10" pos="0.85 0.20 0.14" {_vis("0.85 0.85 0.88 1")}/>',
        "    </body>",
        # Overhead shelf with Sterilin boxes + caution
        '    <body name="culture_shelf" pos="0.0 2.55 1.25">',
        f'      <geom type="box" size="1.00 0.18 0.015" {_vis("0.55 0.50 0.42 1",1,1)}/>',
        f'      <geom name="sterilin_0" type="box" size="0.12 0.10 0.08" pos="-0.50 0 0.10" {_vis("0.85 0.75 0.55 1")}/>',
        f'      <geom name="sterilin_1" type="box" size="0.12 0.10 0.08" pos="-0.20 0 0.10" {_vis("0.88 0.78 0.58 1")}/>',
        f'      <geom name="carboy" type="cylinder" size="0.08 0.14" pos="0.25 0 0.16" {_vis("0.75 0.88 0.95 0.4")}/>',
        f'      <geom name="caution_sign" type="box" size="0.08 0.005 0.08" pos="0.55 -0.18 0.05" {_vis("0.95 0.85 0.10 1")}/>',
        "    </body>",
        # Static scientist mannequin (visual only)
        '    <body name="scientist_mannequin" pos="-0.15 1.55 0.95">',
        f'      <geom name="coat_torso" type="box" size="0.18 0.10 0.28" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom name="coat_head" type="sphere" size="0.09" pos="0 0 0.40" {_vis("0.75 0.60 0.50 1")}/>',
        f'      <geom name="hijab_proxy" type="ellipsoid" size="0.11 0.12 0.10" pos="0 0.02 0.38" {_vis("0.55 0.40 0.70 1")}/>',
        f'      <geom name="arm_l" type="capsule" size="0.035 0.18" pos="-0.22 0.15 -0.05" euler="0.8 0 0.3" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom name="arm_r" type="capsule" size="0.035 0.18" pos=" 0.22 0.20 -0.02" euler="1.0 0 -0.2" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom name="glove_l" type="sphere" size="0.04" pos="-0.28 0.32 -0.18" {_vis("0.45 0.35 0.70 1")}/>',
        f'      <geom name="glove_r" type="sphere" size="0.04" pos=" 0.30 0.38 -0.15" {_vis("0.45 0.35 0.70 1")}/>',
        "    </body>",
        '    <body name="stool_culture" pos="-0.4 1.55 0.32">',
        f'      <geom type="cylinder" size="0.14 0.025" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.03 0.26" pos="0 0 -0.26" {_vis("0.25 0.25 0.28 1",1,1)}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _equipment_bay_xml() -> str:
    """BSC / incubator / liquid handler / cyclers (real-lab research batch)."""
    lines = [
        '    <!-- ===== Equipment bay (research batch 2) ===== -->',
        # Biosafety cabinet
        '    <body name="biosafety_cabinet" pos="-3.5 2.4 0.95">',
        f'      <geom name="bsc_shell" type="box" size="0.95 0.40 0.70" {_vis("0.88 0.90 0.92 1",1,1)}/>',
        f'      <geom name="bsc_sash" type="box" size="0.88 0.01 0.28" pos="0 -0.42 0.05" {_vis("0.55 0.75 0.90 0.35")}/>',
        f'      <geom name="bsc_work" type="box" size="0.88 0.35 0.015" pos="0 -0.02 -0.55" {_vis("0.72 0.74 0.76 1",1,1)}/>',
        f'      <geom name="bsc_grille" type="box" size="0.88 0.04 0.015" pos="0 -0.38 -0.52" {_vis("0.25 0.28 0.30 1")}/>',
        f'      <geom name="bsc_hepa" type="box" size="0.70 0.30 0.08" pos="0 0 0.78" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom name="bsc_panel" type="box" size="0.12 0.02 0.06" pos="0.70 -0.42 0.45" {_vis("0.12 0.15 0.18 1")}/>',
        f'      <light name="bsc_lamp" pos="0 -0.1 0.55" dir="0 0 -1" diffuse="0.9 0.9 0.85"/>',
        "    </body>",
        # CO2 incubator + tank
        '    <body name="incubator_co2" pos="-3.5 3.5 0.70">',
        f'      <geom type="box" size="0.40 0.35 0.70" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom name="inc_door" type="box" size="0.36 0.02 0.62" pos="0 -0.37 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom name="inc_glass" type="box" size="0.30 0.01 0.50" pos="0 -0.34 0" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom name="inc_shelf_0" type="box" size="0.32 0.28 0.008" pos="0 0 -0.25" {_vis("0.75 0.78 0.80 1")}/>',
        f'      <geom name="inc_shelf_1" type="box" size="0.32 0.28 0.008" pos="0 0 0.05" {_vis("0.75 0.78 0.80 1")}/>',
        f'      <geom name="inc_flask_0" type="box" size="0.04 0.025 0.012" pos="-0.10 0 -0.22" {_vis("0.90 0.40 0.40 0.5")}/>',
        f'      <geom name="inc_flask_1" type="box" size="0.04 0.025 0.012" pos="0.10 0 0.08" {_vis("0.90 0.40 0.40 0.5")}/>',
        f'      <geom name="inc_lcd" type="box" size="0.08 0.01 0.04" pos="0.20 -0.38 0.50" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="co2_tank" pos="-4.2 3.5 0.55">',
        f'      <geom type="cylinder" size="0.10 0.55" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.04 0.08" pos="0 0 0.60" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.105 0.04" pos="0 0 -0.52" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # Liquid handler
        '    <body name="liquid_handler" pos="-1.5 3.6 0.55">',
        f'      <geom type="box" size="0.55 0.35 0.08" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.50 0.30 0.25" pos="0 0 0.30" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.02 0.25 0.02" pos="0 0 0.55" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.04 0.04 0.08" pos="0.10 0 0.42" {_vis("0.35 0.55 0.75 1")}/>',
        f'      <geom name="ot_slot_0" type="box" size="0.064 0.043 0.005" pos="-0.20 -0.05 0.09" {_vis("0.20 0.55 0.35 1")}/>',
        f'      <geom name="ot_slot_1" type="box" size="0.064 0.043 0.005" pos="-0.05 -0.05 0.09" {_vis("0.20 0.55 0.35 1")}/>',
        f'      <geom name="ot_slot_2" type="box" size="0.064 0.043 0.005" pos="0.10 -0.05 0.09" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom name="ot_slot_3" type="box" size="0.064 0.043 0.005" pos="0.25 -0.05 0.09" {_vis("0.15 0.40 0.80 1")}/>',
        "    </body>",
        # Thermocycler
        '    <body name="thermocycler" pos="0.2 3.5 0.50">',
        f'      <geom type="box" size="0.22 0.18 0.12" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom name="tc_lid" type="box" size="0.18 0.14 0.03" pos="0 0.05 0.16" euler="-0.8 0 0" {_vis("0.25 0.35 0.55 1")}/>',
        f'      <geom name="tc_block" type="box" size="0.12 0.08 0.02" pos="0 0 0.14" {_vis("0.70 0.72 0.75 1")}/>',
        f'      <geom name="tc_lcd" type="box" size="0.08 0.01 0.04" pos="0 -0.18 0.05" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        # Vortex / balance / water bath / heat block / nanodrop / gel / shaker
        '    <body name="vortex_mixer" pos="0.7 3.4 0.48">',
        f'      <geom type="box" size="0.08 0.08 0.06" {_vis("0.15 0.15 0.18 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.035 0.025" pos="0 0 0.08" {_vis("0.25 0.25 0.28 1")}/>',
        f'      <geom type="cylinder" size="0.025 0.02" pos="0 0 0.12" {_vis("0.12 0.12 0.14 1")}/>',
        "    </body>",
        '    <body name="balance_analytical" pos="1.1 3.5 0.55">',
        f'      <geom type="box" size="0.14 0.12 0.05" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.10 0.12" pos="0 0 0.14" {_vis("0.75 0.88 0.95 0.30")}/>',
        f'      <geom type="cylinder" size="0.04 0.008" pos="0 0 0.06" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.05 0.01 0.025" pos="0 -0.13 0.02" {_vis("0.15 0.20 0.30 1")}/>',
        "    </body>",
        '    <body name="water_bath" pos="1.7 3.5 0.45">',
        f'      <geom type="box" size="0.25 0.18 0.12" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.20 0.14 0.08" pos="0 0 0.04" {_vis("0.45 0.65 0.85 0.45")}/>',
        f'      <geom type="box" size="0.06 0.01 0.03" pos="0.18 -0.10 0.10" {_vis("0.15 0.18 0.22 1")}/>',
        "    </body>",
        '    <body name="heat_block" pos="2.2 3.35 0.48">',
        f'      <geom type="box" size="0.10 0.08 0.06" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.06 0.02" pos="0 0 0.07" {_vis("0.55 0.40 0.25 1")}/>',
        "    </body>",
        '    <body name="nanodrop" pos="2.5 3.4 0.50">',
        f'      <geom type="box" size="0.10 0.08 0.08" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.03 0.02" pos="0 0 0.10" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.05 0.01 0.03" pos="0 -0.09 0.04" {_vis("0.20 0.40 0.70 1")}/>',
        "    </body>",
        # Legacy teaching slab gel (prefer TapeStation / QIAxcel for QC workflows)
        '    <body name="gel_electrophoresis" pos="3.0 3.5 0.45">',
        f'      <geom type="box" size="0.18 0.12 0.06" {_vis("0.75 0.88 0.95 0.45",1,1)}/>',
        f'      <geom type="box" size="0.08 0.06 0.08" pos="0.28 0 0.02" {_vis("0.15 0.15 0.18 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.01 0.02" pos="0.28 -0.08 0.06" {_vis("0.95 0.85 0.15 1")}/>',
        "    </body>",
        '    <body name="orbital_shaker" pos="3.6 3.4 0.48">',
        f'      <geom type="box" size="0.16 0.14 0.06" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.14 0.12 0.01" pos="0 0 0.07" {_vis("0.25 0.28 0.30 1")}/>',
        f'      <geom type="cylinder" size="0.035 0.05" pos="-0.05 0 0.12" {_vis("0.85 0.90 0.95 0.4")}/>',
        f'      <geom type="cylinder" size="0.035 0.05" pos="0.05 0 0.12" {_vis("0.85 0.90 0.95 0.4")}/>',
        "    </body>",
        '    <body name="autoclave" pos="4.3 3.3 0.55">',
        f'      <geom type="box" size="0.30 0.28 0.35" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.18 0.02" pos="0 -0.30 0" euler="1.57 0 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0.15 -0.30 0.25" {_vis("0.15 0.18 0.22 1")}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _cold_storage_xml() -> str:
    """ULT / −20 / fridge alley opposite incubators."""
    lines = [
        '    <!-- ===== Cold storage alley ===== -->',
        '    <body name="freezer_minus80" pos="4.5 1.0 0.95">',
        f'      <geom type="box" size="0.45 0.40 0.95" {_vis("0.82 0.84 0.88 1",1,1)}/>',
        f'      <geom name="ult_door_l" type="box" size="0.20 0.02 0.85" pos="-0.22 -0.42 0" {_vis("0.70 0.72 0.78 1")}/>',
        f'      <geom name="ult_door_r" type="box" size="0.20 0.02 0.85" pos="0.22 -0.42 0" {_vis("0.70 0.72 0.78 1")}/>',
        f'      <geom name="ult_handle_l" type="box" size="0.02 0.03 0.12" pos="-0.05 -0.46 0.2" {_vis("0.25 0.25 0.28 1")}/>',
        f'      <geom name="ult_handle_r" type="box" size="0.02 0.03 0.12" pos="0.05 -0.46 0.2" {_vis("0.25 0.25 0.28 1")}/>',
        f'      <geom name="ult_panel" type="box" size="0.10 0.02 0.06" pos="0 -0.43 0.75" {_vis("0.15 0.18 0.22 1")}/>',
    ]
    for i, (x, z) in enumerate(((-0.15, 0.3), (0.0, 0.3), (0.15, 0.3), (-0.15, 0.0), (0.0, 0.0), (0.15, 0.0))):
        lines.append(
            f'      <geom name="cryobox_{i}" type="box" size="0.06 0.06 0.05" '
            f'pos="{x:.2f} 0.05 {z:.2f}" {_vis("0.95 0.85 0.25 1")}/>'
        )
    lines += [
        "    </body>",
        '    <body name="freezer_minus20" pos="4.5 -0.3 0.90">',
        f'      <geom type="box" size="0.40 0.35 0.90" {_vis("0.88 0.90 0.92 1",1,1)}/>',
        f'      <geom type="box" size="0.36 0.02 0.80" pos="0 -0.37 0" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="box" size="0.08 0.02 0.04" pos="0 -0.40 0.60" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        '    <body name="fridge_4c" pos="4.5 -1.5 0.85">',
        f'      <geom type="box" size="0.38 0.32 0.85" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.34 0.02 0.75" pos="0 -0.34 0" {_vis("0.80 0.82 0.85 1")}/>',
        f'      <geom type="box" size="0.30 0.01 0.55" pos="0 -0.32 0" {_vis("0.70 0.85 0.95 0.35")}/>',
        f'      <geom type="cylinder" size="0.04 0.10" pos="-0.12 0 0.2" {_vis("0.85 0.40 0.40 0.5")}/>',
        f'      <geom type="cylinder" size="0.04 0.10" pos="0.08 0 0.2" {_vis("0.40 0.70 0.45 0.5")}/>',
        "    </body>",
        '    <body name="cryo_dewar" pos="3.6 -0.8 0.55">',
        f'      <geom type="cylinder" size="0.22 0.45" {_vis("0.75 0.78 0.85 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.12 0.08" pos="0 0 0.50" {_vis("0.55 0.58 0.65 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="0.18 0 -0.40" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="-0.18 0 -0.40" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="0 0.18 -0.40" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="0 -0.18 -0.40" {_vis("0.20 0.20 0.22 1")}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _safety_doors_xml() -> str:
    """Doors, sink/eyewash, extinguisher, sharps, spill kit, whiteboard, lights."""
    lines = [
        '    <!-- ===== Safety / doors / extras ===== -->',
        '    <body name="lab_door" pos="-5.2 3.8 1.05">',
        f'      <geom name="door_frame" type="box" size="0.08 0.55 1.10" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom name="door_leaf" type="box" size="0.04 0.45 1.00" pos="0.35 -0.15 0" euler="0 0 -0.7" {_vis("0.55 0.70 0.85 0.55")}/>',
        f'      <geom name="door_handle" type="cylinder" size="0.015 0.04" pos="0.55 -0.35 0" euler="1.57 0 0" {_vis("0.75 0.75 0.78 1")}/>',
        "    </body>",
        '    <body name="sink_station" pos="-4.5 0.2 0.45">',
        f'      <geom type="box" size="0.35 0.30 0.02" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.32 0.25 0.40" pos="0 0 -0.42" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom name="sink_basin" type="box" size="0.18 0.14 0.06" pos="0 0 0.02" {_vis("0.70 0.72 0.75 1")}/>',
        f'      <geom name="faucet" type="cylinder" size="0.015 0.12" pos="0 0.12 0.14" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom name="faucet_spout" type="cylinder" size="0.012 0.08" pos="0 0.04 0.22" euler="1.2 0 0" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom name="eyewash" type="cylinder" size="0.04 0.05" pos="0.22 0.05 0.08" {_vis("0.15 0.55 0.85 1")}/>',
        "    </body>",
        '    <body name="sharps_container" pos="-4.0 0.5 0.55">',
        f'      <geom type="box" size="0.08 0.08 0.14" {_vis("0.95 0.85 0.15 1",1,1)}/>',
        f'      <geom type="box" size="0.06 0.06 0.02" pos="0 0 0.15" {_vis("0.25 0.25 0.28 1")}/>',
        f'      <geom type="box" size="0.05 0.005 0.04" pos="0 -0.085 0.05" {_vis("0.85 0.15 0.12 1")}/>',
        "    </body>",
        '    <body name="fire_extinguisher" pos="-5.35 1.5 0.70">',
        f'      <geom type="cylinder" size="0.07 0.28" {_vis("0.85 0.15 0.12 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.03 0.06" pos="0 0 0.32" {_vis("0.25 0.25 0.28 1")}/>',
        f'      <geom type="box" size="0.04 0.02 0.04" pos="0.06 0 0.28" {_vis("0.75 0.75 0.78 1")}/>',
        "    </body>",
        '    <body name="spill_kit" pos="-4.8 -0.5 0.25">',
        f'      <geom type="box" size="0.18 0.12 0.22" {_vis("0.95 0.55 0.10 1",1,1)}/>',
        f'      <geom type="box" size="0.10 0.005 0.06" pos="0 -0.125 0.05" {_vis("0.95 0.85 0.10 1")}/>',
        "    </body>",
        '    <body name="whiteboard" pos="0 4.35 1.40">',
        f'      <geom type="box" size="1.20 0.03 0.55" {_vis("0.95 0.95 0.96 1",1,1)}/>',
        f'      <geom type="box" size="1.22 0.02 0.57" pos="0 0.02 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.15 0.005 0.20" pos="-0.6 0.04 0.1" {_vis("0.95 0.90 0.55 1")}/>',
        "    </body>",
        '    <body name="wall_cabinet_0" pos="-2.0 4.2 2.0">',
        f'      <geom type="box" size="0.70 0.20 0.30" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.32 0.01 0.26" pos="-0.35 -0.21 0" {_vis("0.85 0.86 0.88 1")}/>',
        f'      <geom type="box" size="0.32 0.01 0.26" pos="0.35 -0.21 0" {_vis("0.85 0.86 0.88 1")}/>',
        "    </body>",
        '    <body name="wall_cabinet_1" pos="2.0 4.2 2.0">',
        f'      <geom type="box" size="0.70 0.20 0.30" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.32 0.01 0.26" pos="-0.35 -0.21 0" {_vis("0.85 0.86 0.88 1")}/>',
        f'      <geom type="box" size="0.32 0.01 0.26" pos="0.35 -0.21 0" {_vis("0.85 0.86 0.88 1")}/>',
        "    </body>",
        '    <body name="lab_cart_tall" pos="-0.8 1.0 0.70">',
        f'      <geom type="box" size="0.25 0.20 0.015" pos="0 0 -0.40" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.25 0.20 0.015" pos="0 0 0.00" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.25 0.20 0.015" pos="0 0 0.40" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.015 0.55" pos="-0.22 -0.18 0" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.015 0.55" pos="0.22 -0.18 0" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.015 0.55" pos="-0.22 0.18 0" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.015 0.55" pos="0.22 0.18 0" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.06 0.06" pos="0 0 0.08" {_vis("0.15 0.45 0.85 1")}/>',
        "    </body>",
        '    <body name="scientist_2" pos="-1.2 -1.8 0.95">',
        f'      <geom type="box" size="0.16 0.09 0.26" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="sphere" size="0.08" pos="0 0 0.36" {_vis("0.75 0.60 0.50 1")}/>',
        f'      <geom type="capsule" size="0.03 0.16" pos="-0.20 0.10 -0.05" euler="0.6 0 0.4" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="capsule" size="0.03 0.16" pos="0.20 0.10 -0.05" euler="0.6 0 -0.4" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="sphere" size="0.035" pos="-0.28 0.25 -0.15" {_vis("0.25 0.55 0.85 1")}/>',
        f'      <geom type="sphere" size="0.035" pos="0.28 0.25 -0.15" {_vis("0.25 0.55 0.85 1")}/>',
        "    </body>",
        # Track lights
        f'    <geom name="track_rail_0" type="box" size="2.0 0.03 0.02" pos="-1.5 1.0 2.70" {_vis("0.35 0.38 0.42 1")}/>',
        f'    <geom name="track_rail_1" type="box" size="2.0 0.03 0.02" pos="1.5 -1.0 2.70" {_vis("0.35 0.38 0.42 1")}/>',
    ]
    for i, x in enumerate((-2.5, -1.5, -0.5, 0.5)):
        lines += [
            f'    <body name="track_can_{i}" pos="{x:.1f} 1.0 2.55">',
            f'      <geom type="cylinder" size="0.04 0.05" {_vis("0.25 0.28 0.32 1")}/>',
            f'      <light pos="0 0 -0.05" dir="0 0 -1" diffuse="0.6 0.6 0.55"/>',
            "    </body>",
        ]
    return "\n".join(lines)


def _dense_instruments_xml() -> str:
    """Batch 3 — plate reader, qPCR, cabinets, washers, teaching extras."""
    lines = [
        '    <!-- ===== Dense instruments (batch 3) ===== -->',
        '    <body name="plate_reader" pos="0.8 2.6 0.55">',
        f'      <geom type="box" size="0.28 0.22 0.18" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.08 0.015" pos="0 -0.18 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0.15 -0.23 0.08" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="qpcr_machine" pos="1.5 2.6 0.55">',
        f'      <geom type="box" size="0.25 0.20 0.20" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.18 0.14 0.03" pos="0 0 0.22" {_vis("0.25 0.35 0.55 1")}/>',
        f'      <geom type="box" size="0.10 0.01 0.05" pos="0 -0.21 0.05" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="pcr_workstation" pos="-2.2 2.6 0.85">',
        f'      <geom type="box" size="0.55 0.35 0.55" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.50 0.01 0.35" pos="0 -0.36 0.05" {_vis("0.55 0.75 0.90 0.35")}/>',
        f'      <geom type="box" size="0.50 0.30 0.015" pos="0 0 -0.40" {_vis("0.75 0.78 0.80 1",1,1)}/>',
        f'      <geom type="box" size="0.06 0.04 0.03" pos="-0.20 0 -0.35" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom type="box" size="0.06 0.04 0.025" pos="-0.05 0 -0.35" {_vis("0.15 0.40 0.80 1")}/>',
        "    </body>",
        '    <body name="plate_washer" pos="2.2 2.6 0.50">',
        f'      <geom type="box" size="0.22 0.18 0.15" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.10 0.08 0.02" pos="0 -0.12 0.02" {_vis("0.55 0.75 0.55 1")}/>',
        "    </body>",
        '    <body name="hotplate_stirrer" pos="2.8 2.5 0.48">',
        f'      <geom type="box" size="0.10 0.10 0.06" {_vis("0.25 0.25 0.28 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.07 0.01" pos="0 0 0.07" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.06" pos="0 0 0.12" {_vis("0.75 0.88 0.95 0.4")}/>',
        "    </body>",
        '    <body name="ph_meter" pos="3.2 2.55 0.52">',
        f'      <geom type="box" size="0.08 0.06 0.10" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.05 0.01 0.03" pos="0 -0.07 0.04" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="cylinder" size="0.008 0.12" pos="0.10 0 0.08" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.012 0.04" pos="0.10 0 -0.02" {_vis("0.75 0.88 0.95 0.5")}/>',
        "    </body>",
        '    <body name="chemical_cabinet" pos="5.0 -2.8 0.70">',
        f'      <geom type="box" size="0.45 0.30 0.70" {_vis("0.95 0.85 0.15 1",1,1)}/>',
        f'      <geom type="box" size="0.20 0.02 0.60" pos="-0.22 -0.32 0" {_vis("0.90 0.80 0.12 1")}/>',
        f'      <geom type="box" size="0.20 0.02 0.60" pos="0.22 -0.32 0" {_vis("0.90 0.80 0.12 1")}/>',
        f'      <geom type="box" size="0.12 0.01 0.08" pos="0 -0.33 0.45" {_vis("0.85 0.15 0.12 1")}/>',
        "    </body>",
        '    <body name="solvent_cabinet" pos="5.0 -3.6 0.35">',
        f'      <geom type="box" size="0.35 0.25 0.35" {_vis("0.85 0.25 0.15 1",1,1)}/>',
        f'      <geom type="box" size="0.30 0.02 0.28" pos="0 -0.27 0" {_vis("0.75 0.20 0.12 1")}/>',
        "    </body>",
        '    <body name="ice_machine" pos="-5.0 -2.5 0.70">',
        f'      <geom type="box" size="0.35 0.30 0.55" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.25 0.02 0.15" pos="0 -0.32 0.15" {_vis("0.70 0.85 0.95 0.5")}/>',
        f'      <geom type="box" size="0.20 0.15 0.08" pos="0 0 -0.35" {_vis("0.85 0.92 0.98 0.6")}/>',
        "    </body>",
        '    <body name="dishwasher_lab" pos="-5.0 -3.4 0.55">',
        f'      <geom type="box" size="0.35 0.30 0.45" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.30 0.02 0.35" pos="0 -0.32 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0.15 -0.33 0.30" {_vis("0.15 0.18 0.22 1")}/>',
        "    </body>",
        '    <body name="microwave_lab" pos="-3.8 -3.4 0.70">',
        f'      <geom type="box" size="0.25 0.20 0.18" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.18 0.01 0.12" pos="0 -0.21 0" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.04 0.01 0.08" pos="0.18 -0.21 0" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        '    <body name="glove_box_wall" pos="-5.35 0.8 1.40">',
        f'      <geom type="box" size="0.04 0.18 0.12" {_vis("0.25 0.55 0.85 1")}/>',
        f'      <geom type="cylinder" size="0.03 0.02" pos="0.05 0 0" euler="0 1.57 0" {_vis("0.12 0.12 0.14 1")}/>',
        "    </body>",
        '    <body name="paper_towel" pos="-5.0 0.5 1.20">',
        f'      <geom type="box" size="0.08 0.06 0.10" {_vis("0.92 0.93 0.95 1")}/>',
        "    </body>",
        '    <body name="clock_wall" pos="3.5 4.4 2.0">',
        f'      <geom type="cylinder" size="0.12 0.03" euler="1.57 0 0" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="box" size="0.005 0.08 0.005" pos="0 -0.02 0.02" {_vis("0.15 0.15 0.18 1")}/>',
        "    </body>",
        '    <body name="emergency_shower" pos="-5.2 -0.2 2.2">',
        f'      <geom type="cylinder" size="0.02 0.40" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="cylinder" size="0.12 0.02" pos="0 0 -0.35" {_vis("0.85 0.15 0.12 1")}/>',
        f'      <geom type="box" size="0.08 0.02 0.02" pos="0.15 0 0.2" {_vis("0.85 0.15 0.12 1")}/>',
        "    </body>",
        '    <body name="projector_screen" pos="2.5 4.35 1.80">',
        f'      <geom type="box" size="0.90 0.02 0.55" {_vis("0.92 0.92 0.90 1")}/>',
        f'      <geom type="cylinder" size="0.03 0.95" pos="0 0 0.58" euler="0 1.57 0" {_vis("0.55 0.58 0.62 1")}/>',
        "    </body>",
        # Extra stools around teaching benches
        '    <body name="stool_black_2" pos="-1.6 -1.7 0.35">',
        f'      <geom type="cylinder" size="0.14 0.025" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.03 0.28" pos="0 0 -0.28" {_vis("0.25 0.25 0.28 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.14 0.008" pos="0 0 -0.35" {_vis("0.20 0.20 0.22 1")}/>',
        "    </body>",
        '    <body name="stool_black_3" pos="1.5 -1.7 0.35">',
        f'      <geom type="cylinder" size="0.14 0.025" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.03 0.28" pos="0 0 -0.28" {_vis("0.25 0.25 0.28 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.14 0.008" pos="0 0 -0.35" {_vis("0.20 0.20 0.22 1")}/>',
        "    </body>",
        # Extra aquarium on black bench
        '    <body name="aquarium_bench" pos="-1.5 -2.2 0.65">',
        f'      <geom type="box" size="0.35 0.22 0.18" {_vis("0.20 0.50 0.80 0.35",1,1)}/>',
        f'      <geom type="ellipsoid" size="0.06 0.04 0.03" pos="-0.10 0 -0.08" {_vis("0.45 0.32 0.18 1")}/>',
        f'      <geom type="ellipsoid" size="0.04 0.04 0.05" pos="0.12 0 -0.05" {_vis("0.85 0.45 0.35 1")}/>',
        f'      <light pos="0 0 0.15" dir="0 0 -1" diffuse="0.2 0.4 0.9"/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _tissue_culture_suite_xml() -> str:
    """Isolated TC suite: 2× BSC interiors, aspirator, Countess, bead bath (batch 4)."""
    lines = [
        '    <!-- ===== Tissue-culture suite (batch 4 / photo+SOP) ===== -->',
        # Glass partition + corridor into suite (y≈5.5+)
        f'    <geom name="tc_partition" type="box" size="3.5 0.06 1.20" pos="-2.5 5.2 1.20" {_vis("0.70 0.85 0.95 0.35",1,1)}/>',
        f'    <geom name="tc_door_leaf" type="box" size="0.04 0.40 1.00" pos="-5.2 5.2 1.05" euler="0 0 0.5" {_vis("0.55 0.70 0.85 0.55")}/>',
        '    <body name="coat_hooks" pos="-5.4 5.0 1.50">',
        f'      <geom type="box" size="0.02 0.25 0.04" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.015 0.04" pos="0 -0.15 -0.06" euler="1.2 0 0" {_vis("0.75 0.75 0.78 1")}/>',
        f'      <geom type="cylinder" size="0.015 0.04" pos="0 0.0 -0.06" euler="1.2 0 0" {_vis("0.75 0.75 0.78 1")}/>',
        f'      <geom type="cylinder" size="0.015 0.04" pos="0 0.15 -0.06" euler="1.2 0 0" {_vis("0.75 0.75 0.78 1")}/>',
        f'      <geom type="box" size="0.08 0.04 0.18" pos="0.12 -0.15 -0.25" {_vis("0.95 0.95 0.96 1")}/>',
        "    </body>",
        # BSC #2 with detailed interior (left=sterile, right=waste)
        '    <body name="bsc_tc_primary" pos="-3.8 6.4 0.95">',
        f'      <geom type="box" size="0.95 0.42 0.70" {_vis("0.88 0.90 0.92 1",1,1)}/>',
        f'      <geom type="box" size="0.88 0.01 0.30" pos="0 -0.44 0.05" {_vis("0.55 0.75 0.90 0.35")}/>',
        f'      <geom type="box" size="0.88 0.36 0.015" pos="0 -0.02 -0.55" {_vis("0.72 0.74 0.76 1",1,1)}/>',
        f'      <geom type="box" size="0.88 0.04 0.015" pos="0 -0.40 -0.52" {_vis("0.25 0.28 0.30 1")}/>',
        f'      <geom type="box" size="0.70 0.30 0.08" pos="0 0 0.78" {_vis("0.75 0.78 0.82 1")}/>',
        # UV lamp bar (Commons UV Sterilisation)
        f'      <geom name="bsc_uv_bar" type="cylinder" size="0.015 0.70" pos="0 0.15 0.55" euler="0 1.57 0" {_vis("0.55 0.75 0.95 0.7")}/>',
        # Left: tip boxes + pipette stand + media
        f'      <geom type="box" size="0.055 0.04 0.03" pos="-0.55 -0.05 -0.48" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom type="box" size="0.055 0.04 0.03" pos="-0.40 -0.05 -0.48" {_vis("0.25 0.60 0.40 1")}/>',
        f'      <geom type="box" size="0.05 0.03 0.035" pos="-0.65 0.10 -0.48" {_vis("0.22 0.24 0.26 1")}/>',
        f'      <geom type="cylinder" size="0.007 0.10" pos="-0.68 0.10 -0.35" {_vis("0.95 0.75 0.15 1")}/>',
        f'      <geom type="cylinder" size="0.007 0.11" pos="-0.65 0.10 -0.34" {_vis("0.85 0.25 0.20 1")}/>',
        f'      <geom type="cylinder" size="0.008 0.12" pos="-0.62 0.10 -0.33" {_vis("0.15 0.45 0.85 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.10" pos="-0.25 -0.10 -0.42" {_vis("0.90 0.40 0.45 0.55")}/>',
        f'      <geom type="cylinder" size="0.025 0.015" pos="-0.25 -0.10 -0.30" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="cylinder" size="0.025 0.07" pos="-0.10 -0.15 -0.45" {_vis("0.85 0.90 0.95 0.55")}/>',
        # Serological pipette aid
        f'      <geom type="cylinder" size="0.025 0.12" pos="0.05 -0.05 -0.35" {_vis("0.92 0.93 0.95 1")}/>',
        f'      <geom type="cylinder" size="0.012 0.08" pos="0.05 -0.05 -0.50" {_vis("0.75 0.88 0.95 0.5")}/>',
        # Right: waste bag + tip cull
        f'      <geom type="box" size="0.06 0.05 0.08" pos="0.55 -0.10 -0.45" {_vis("0.85 0.55 0.12 1")}/>',
        f'      <geom type="box" size="0.05 0.04 0.002" pos="0.55 -0.10 -0.36" {_vis("0.95 0.85 0.10 1")}/>',
        f'      <geom type="box" size="0.04 0.025 0.012" pos="0.35 -0.05 -0.50" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'      <light name="bsc_tc_lamp" pos="0 -0.1 0.55" dir="0 0 -1" diffuse="0.95 0.95 0.88"/>',
        "    </body>",
        # Vacuum aspirator trap beside BSC
        '    <body name="aspirator_trap" pos="-2.6 6.1 0.55">',
        f'      <geom type="cylinder" size="0.09 0.18" {_vis("0.75 0.88 0.95 0.45",1,1)}/>',
        f'      <geom type="cylinder" size="0.08 0.08" pos="0 0 -0.05" {_vis("0.90 0.35 0.45 0.7")}/>',
        f'      <geom type="cylinder" size="0.015 0.20" pos="0.12 0 0.25" {_vis("0.25 0.25 0.28 1")}/>',
        f'      <geom type="cylinder" size="0.012 0.25" pos="0.12 -0.20 0.35" euler="1.0 0 0" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="box" size="0.08 0.06 0.04" pos="0 0.15 0.25" {_vis("0.15 0.15 0.18 1")}/>',
        "    </body>",
        # Second BSC (simpler shell)
        '    <body name="bsc_tc_secondary" pos="-1.5 6.4 0.95">',
        f'      <geom type="box" size="0.90 0.40 0.70" {_vis("0.88 0.90 0.92 1",1,1)}/>',
        f'      <geom type="box" size="0.82 0.01 0.28" pos="0 -0.42 0.05" {_vis("0.55 0.75 0.90 0.35")}/>',
        f'      <geom type="box" size="0.82 0.34 0.015" pos="0 0 -0.55" {_vis("0.72 0.74 0.76 1",1,1)}/>',
        f'      <geom type="box" size="0.05 0.035 0.03" pos="-0.40 0 -0.48" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom type="cylinder" size="0.03 0.08" pos="0.30 0 -0.44" {_vis("0.90 0.40 0.45 0.5")}/>',
        "    </body>",
        # Incubator stack #2
        '    <body name="incubator_co2_b" pos="0.3 6.5 0.70">',
        f'      <geom type="box" size="0.38 0.32 0.70" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.34 0.02 0.60" pos="0 -0.34 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.28 0.01 0.48" pos="0 -0.31 0" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0.18 -0.35 0.50" {_vis("0.15 0.25 0.40 1")}/>',
        f'      <geom type="box" size="0.04 0.025 0.012" pos="-0.10 0 -0.20" {_vis("0.90 0.40 0.40 0.5")}/>',
        f'      <geom type="box" size="0.04 0.025 0.012" pos="0.10 0 0.10" {_vis("0.90 0.40 0.40 0.5")}/>',
        "    </body>",
        # Bead/water bath with media bottles
        '    <body name="bead_bath_tc" pos="1.0 6.2 0.48">',
        f'      <geom type="box" size="0.22 0.16 0.12" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.18 0.12 0.08" pos="0 0 0.04" {_vis("0.75 0.65 0.40 0.7")}/>',
        f'      <geom type="cylinder" size="0.035 0.09" pos="-0.06 0 0.12" {_vis("0.90 0.40 0.45 0.55")}/>',
        f'      <geom type="cylinder" size="0.035 0.09" pos="0.06 0 0.12" {_vis("0.85 0.90 0.95 0.5")}/>',
        "    </body>",
        # Cell counter + hemocytometer station
        '    <body name="cell_counter" pos="1.7 6.3 0.52">',
        f'      <geom type="box" size="0.14 0.12 0.12" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.01 0.05" pos="0 -0.13 0.04" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="box" size="0.05 0.04 0.01" pos="0 0 0.13" {_vis("0.75 0.88 0.95 0.5")}/>',
        "    </body>",
        '    <body name="tc_scope_station" pos="2.5 6.3 0.55">',
        f'      <geom type="box" size="0.35 0.30 0.02" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.10 0.08 0.03" pos="-0.05 0 0.05" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.06 0.05 0.008" pos="-0.05 0 0.10" {_vis("0.35 0.38 0.42 1")}/>',
        f'      <geom type="cylinder" size="0.025 0.02" pos="-0.05 0 0.07" {_vis("0.20 0.22 0.25 1")}/>',
        f'      <geom type="box" size="0.04 0.04 0.008" pos="0.15 0.05 0.03" {_vis("0.75 0.88 0.95 0.5")}/>',
        f'      <geom type="box" size="0.04 0.03 0.03" pos="0.18 -0.10 0.05" {_vis("0.55 0.72 0.88 1")}/>',
        f'      <geom type="cylinder" size="0.02 0.05" pos="0.25 -0.10 0.07" {_vis("0.85 0.90 0.95 0.55")}/>',
        "    </body>",
        # Media fridge + tip bag stand + T75 stack + stripette box
        '    <body name="tc_media_fridge" pos="3.4 6.4 0.75">',
        f'      <geom type="box" size="0.32 0.28 0.75" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.28 0.02 0.65" pos="0 -0.30 0" {_vis("0.80 0.82 0.85 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.12" pos="-0.10 0 0.15" {_vis("0.90 0.40 0.45 0.5")}/>',
        f'      <geom type="cylinder" size="0.04 0.12" pos="0.08 0 0.15" {_vis("0.40 0.70 0.85 0.5")}/>',
        "    </body>",
        '    <body name="tip_waste_stand" pos="-2.7 5.7 0.35">',
        f'      <geom type="cylinder" size="0.08 0.02" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.07 0.07 0.12" pos="0 0 0.12" {_vis("0.85 0.55 0.12 0.8")}/>',
        "    </body>",
        '    <body name="t75_stack" pos="0.8 5.7 0.55">',
        f'      <geom type="box" size="0.12 0.10 0.015" pos="0 0 0" {_vis("0.85 0.90 0.95 0.5")}/>',
        f'      <geom type="box" size="0.12 0.10 0.015" pos="0 0 0.03" {_vis("0.85 0.90 0.95 0.5")}/>',
        f'      <geom type="box" size="0.12 0.10 0.015" pos="0 0 0.06" {_vis("0.85 0.90 0.95 0.5")}/>',
        f'      <geom type="box" size="0.12 0.10 0.015" pos="0 0 0.09" {_vis("0.85 0.90 0.95 0.5")}/>',
        "    </body>",
        '    <body name="stripette_box" pos="-0.5 5.8 0.55">',
        f'      <geom type="box" size="0.18 0.08 0.06" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="cylinder" size="0.008 0.20" pos="-0.08 0 0.12" euler="0 1.2 0" {_vis("0.75 0.88 0.95 0.5")}/>',
        f'      <geom type="cylinder" size="0.008 0.22" pos="-0.02 0 0.12" euler="0 1.2 0" {_vis("0.75 0.88 0.95 0.5")}/>',
        f'      <geom type="cylinder" size="0.008 0.25" pos="0.05 0 0.12" euler="0 1.2 0" {_vis("0.75 0.88 0.95 0.5")}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _molbio_corridor_xml() -> str:
    """Mol-bio / wash corridor: gel doc, blot, rocker, fridge cent, N2, RO, drying rack."""
    lines = [
        '    <!-- ===== Mol-bio / utility corridor (batch 4) ===== -->',
        '    <body name="refrig_centrifuge" pos="-4.5 -4.2 0.55">',
        f'      <geom type="box" size="0.35 0.30 0.35" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.18 0.04" pos="0 0 0.38" {_vis("0.25 0.35 0.55 1")}/>',
        f'      <geom type="box" size="0.10 0.01 0.05" pos="0 -0.31 0.15" {_vis("0.15 0.25 0.40 1")}/>',
        f'      <geom type="box" size="0.10 0.06 0.04" pos="0.20 0.20 0.40" {_vis("0.15 0.40 0.80 1")}/>',
        "    </body>",
        '    <body name="falcon_rack_50" pos="-3.8 -4.0 0.48">',
        f'      <geom type="box" size="0.12 0.08 0.03" {_vis("0.95 0.85 0.25 1",1,1)}/>',
    ]
    for i in range(6):
        x = -0.08 + (i % 3) * 0.08
        y = -0.03 + (i // 3) * 0.06
        lines.append(
            f'      <geom type="cylinder" size="0.015 0.08" pos="{x:.2f} {y:.2f} 0.08" {_vis("0.75 0.88 0.95 0.45")}/>'
        )
    lines += [
        "    </body>",
        '    <body name="gel_doc" pos="-2.8 -4.3 0.65">',
        f'      <geom type="box" size="0.28 0.25 0.35" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        f'      <geom type="box" size="0.22 0.01 0.18" pos="0 -0.26 0.05" {_vis("0.55 0.75 0.90 0.35")}/>',
        f'      <geom type="box" size="0.10 0.08 0.02" pos="0 0 -0.20" {_vis("0.85 0.90 0.95 0.5")}/>',
        f'      <light pos="0 0 0.2" dir="0 0 -1" diffuse="0.3 0.8 0.4"/>',
        "    </body>",
        '    <body name="western_blot" pos="-1.8 -4.2 0.50">',
        f'      <geom type="box" size="0.16 0.12 0.14" {_vis("0.75 0.88 0.95 0.45",1,1)}/>',
        f'      <geom type="box" size="0.10 0.08 0.12" pos="0.28 0 0" {_vis("0.15 0.15 0.18 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.01 0.03" pos="0.28 -0.09 0.08" {_vis("0.95 0.85 0.15 1")}/>',
        "    </body>",
        '    <body name="rocker_2d" pos="-0.9 -4.1 0.48">',
        f'      <geom type="box" size="0.14 0.12 0.05" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.10 0.01" pos="0 0 0.06" euler="0.15 0 0" {_vis("0.85 0.86 0.88 1")}/>',
        f'      <geom type="box" size="0.08 0.06 0.01" pos="0 0 0.08" {_vis("0.95 0.95 0.90 1")}/>',
        "    </body>",
        '    <body name="n2_cylinder" pos="-5.2 -1.5 0.55">',
        f'      <geom type="cylinder" size="0.10 0.55" {_vis("0.55 0.65 0.85 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.04 0.08" pos="0 0 0.60" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.06 0.02 0.04" pos="0.08 0 0.35" {_vis("0.15 0.25 0.55 1")}/>',
        "    </body>",
        '    <body name="ro_di_tower" pos="-5.0 1.2 0.85">',
        f'      <geom type="cylinder" size="0.14 0.55" {_vis("0.85 0.88 0.92 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.05 0.08" pos="0.18 0 0.20" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.08 0.06 0.10" pos="0.18 0 0.40" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        '    <body name="drying_rack" pos="-4.5 0.2 1.35">',
        f'      <geom type="box" size="0.35 0.08 0.25" {_vis("0.75 0.78 0.82 1")}/>',
    ]
    for i in range(8):
        x = -0.25 + i * 0.07
        lines.append(
            f'      <geom type="cylinder" size="0.008 0.10" pos="{x:.2f} -0.05 -0.05" euler="1.0 0 0" {_vis("0.70 0.72 0.75 1")}/>'
        )
        lines.append(
            f'      <geom type="cylinder" size="0.025 0.05" pos="{x:.2f} -0.12 -0.12" {_vis("0.75 0.88 0.95 0.4")}/>'
        )
    lines += [
        "    </body>",
        '    <body name="undercounter_fridge" pos="2.8 1.2 0.35">',
        f'      <geom type="box" size="0.30 0.28 0.35" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.26 0.02 0.28" pos="0 -0.30 0" {_vis("0.80 0.82 0.85 1")}/>',
        f'      <geom type="box" size="0.06 0.02 0.03" pos="0.15 -0.32 0.10" {_vis("0.55 0.58 0.62 1")}/>',
        "    </body>",
        '    <body name="mobile_bench" pos="0.5 -3.5 0.45">',
        f'      <geom type="box" size="0.70 0.35 0.02" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        f'      <geom type="box" size="0.65 0.30 0.35" pos="0 0 -0.37" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="-0.55 -0.28 -0.72" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="0.55 -0.28 -0.72" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="-0.55 0.28 -0.72" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="0.55 0.28 -0.72" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="box" size="0.08 0.06 0.05" pos="-0.30 0 0.05" {_vis("0.15 0.40 0.80 1")}/>',
        f'      <geom type="box" size="0.06 0.04 0.03" pos="0.20 0 0.04" {_vis("0.95 0.85 0.25 1")}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _imaging_suite_xml() -> str:
    """Confocal / fluorescence / flow / cryostat (batch 5)."""
    lines = [
        '    <!-- ===== Imaging & cytometry suite (batch 5) ===== -->',
        '    <body name="confocal_scope" pos="5.5 4.5 0.85">',
        f'      <geom type="box" size="0.55 0.45 0.55" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        f'      <geom type="box" size="0.35 0.30 0.25" pos="0 0 0.15" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="cylinder" size="0.08 0.12" pos="0 0.15 0.45" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.20 0.15 0.35" pos="0.55 0 0" {_vis("0.35 0.38 0.42 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.08 0.08" pos="0 0 -0.20" {_vis("0.70 0.75 0.80 1")}/>',
        f'      <light pos="0 0 0.5" dir="0 0 -1" diffuse="0.4 0.2 0.6"/>',
        "    </body>",
        '    <body name="fluorescent_scope" pos="4.2 4.6 0.70">',
        f'      <geom type="box" size="0.18 0.14 0.04" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.04 0.22" pos="0 0.05 0.25" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="box" size="0.10 0.08 0.12" pos="0.18 0 0.20" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="cylinder" size="0.025 0.06" pos="0 -0.12 0.28" euler="0.9 0 0" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.08 0.06 0.01" pos="0 0 0.10" {_vis("0.35 0.38 0.42 1")}/>',
        "    </body>",
        '    <body name="flow_cytometer" pos="5.8 3.2 0.65">',
        f'      <geom type="box" size="0.40 0.30 0.30" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.25 0.20 0.25" pos="0.55 0 0" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.01 0.08" pos="0 -0.31 0.15" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.08" pos="-0.25 -0.20 0.20" {_vis("0.55 0.75 0.95 0.5")}/>',
        f'      <geom type="cylinder" size="0.04 0.08" pos="-0.10 -0.20 0.20" {_vis("0.95 0.55 0.25 0.5")}/>',
        "    </body>",
        '    <body name="facs_sorter" pos="5.8 1.8 0.85">',
        f'      <geom type="box" size="0.55 0.40 0.55" {_vis("0.88 0.90 0.92 1",1,1)}/>',
        f'      <geom type="box" size="0.45 0.01 0.35" pos="0 -0.42 0.05" {_vis("0.55 0.75 0.90 0.35")}/>',
        f'      <geom type="box" size="0.20 0.15 0.20" pos="0 0 0.20" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.15 0.12 0.25" pos="0.50 0 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.08 0.01 0.05" pos="0 -0.42 0.40" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="cryostat" pos="4.0 3.0 0.70">',
        f'      <geom type="box" size="0.35 0.30 0.45" {_vis("0.85 0.88 0.92 1",1,1)}/>',
        f'      <geom type="box" size="0.28 0.01 0.25" pos="0 -0.32 0.05" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom type="box" size="0.15 0.12 0.08" pos="0 0 0.10" {_vis("0.75 0.88 0.95 0.5")}/>',
        f'      <geom type="cylinder" size="0.03 0.08" pos="0.10 0 0.25" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0.20 -0.32 0.30" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="hypoxia_chamber" pos="4.0 2.0 0.55">',
        f'      <geom type="box" size="0.35 0.28 0.30" {_vis("0.75 0.88 0.95 0.40",1,1)}/>',
        f'      <geom type="box" size="0.30 0.01 0.25" pos="0 -0.29 0" {_vis("0.55 0.75 0.90 0.45")}/>',
        f'      <geom type="box" size="0.08 0.06 0.08" pos="0.30 0 0.15" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.04 0.025 0.012" pos="-0.10 0 -0.10" {_vis("0.90 0.40 0.40 0.5")}/>',
        "    </body>",
        '    <body name="electroporator" pos="3.2 4.5 0.50">',
        f'      <geom type="box" size="0.16 0.12 0.12" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.01 0.05" pos="0 -0.13 0.04" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="box" size="0.04 0.03 0.03" pos="0.12 0 0.14" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        '    <body name="qubit" pos="2.6 4.4 0.50">',
        f'      <geom type="box" size="0.08 0.08 0.10" {_vis("0.15 0.45 0.75 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.02 0.03" pos="0 0 0.12" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # Agilent 4200 TapeStation ≈ 435×510×445 mm (half 0.218×0.255×0.222)
        '    <body name="tape_station" pos="2.0 4.5 0.55">',
        f'      <geom type="box" size="0.218 0.255 0.222" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.10 0.01 0.05" pos="0 -0.26 0.10" {_vis("0.15 0.40 0.70 1")}/>',
        # ScreenTape nest (credit-card cassette)
        f'      <geom type="box" size="0.045 0.005 0.055" pos="0.08 0 0.18" {_vis("0.55 0.78 0.55 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.008" pos="-0.10 0.05 0.24" {_vis("0.85 0.88 0.92 1")}/>',
        f'      <geom type="box" size="0.04 0.03 0.02" pos="0.12 -0.18 0.24" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _freezer_farm_xml() -> str:
    """Backup ULT row + LN2 high-capacity + sensaphone (batch 5)."""
    lines = [
        '    <!-- ===== Freezer farm (batch 5 / UW GS + LIMR cryo) ===== -->',
        f'    <geom name="farm_floor_mark" type="box" size="2.2 0.80 0.005" pos="5.5 -3.8 0.01" {_vis("0.25 0.28 0.35 1")}/>',
    ]
    for i, y in enumerate((-3.0, -3.9, -4.8)):
        lines += [
            f'    <body name="ult_farm_{i}" pos="5.8 {y} 0.95">',
            f'      <geom type="box" size="0.42 0.38 0.95" {_vis("0.80 0.82 0.86 1",1,1)}/>',
            f'      <geom type="box" size="0.18 0.02 0.85" pos="-0.20 -0.40 0" {_vis("0.68 0.70 0.75 1")}/>',
            f'      <geom type="box" size="0.18 0.02 0.85" pos="0.20 -0.40 0" {_vis("0.68 0.70 0.75 1")}/>',
            f'      <geom type="box" size="0.08 0.02 0.05" pos="0 -0.41 0.70" {_vis("0.15 0.18 0.22 1")}/>',
            f'      <geom type="box" size="0.06 0.02 0.04" pos="0.25 -0.41 0.85" {_vis("0.85 0.15 0.12 1")}/>',
            "    </body>",
        ]
    lines += [
        '    <body name="ln2_high_capacity" pos="3.8 -4.8 0.70">',
        f'      <geom type="cylinder" size="0.45 0.55" {_vis("0.70 0.75 0.85 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.48 0.05" pos="0 0 0.58" {_vis("0.55 0.58 0.65 1")}/>',
        f'      <geom type="box" size="0.12 0.08 0.10" pos="0.40 0 0.40" {_vis("0.15 0.18 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.20 0.08" pos="0 0 0.70" {_vis("0.85 0.90 0.95 0.25")}/>',  # vapor fog proxy
        f'      <geom type="box" size="0.08 0.05 0.04" pos="0.35 0.20 0.55" {_vis("0.95 0.85 0.15 1")}/>',
        "    </body>",
        '    <body name="ln2_bulk_tank" pos="2.8 -4.8 0.60">',
        f'      <geom type="cylinder" size="0.28 0.55" {_vis("0.75 0.78 0.85 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.08 0.10" pos="0 0 0.60" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.03 0.40" pos="0.35 0 0.20" euler="0 1.2 0" {_vis("0.55 0.65 0.85 1")}/>',
        "    </body>",
        '    <body name="sensaphone_panel" pos="6.3 -2.2 1.60">',
        f'      <geom type="box" size="0.15 0.06 0.20" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.10 0.01 0.06" pos="0 -0.07 0.05" {_vis("0.15 0.55 0.25 1")}/>',
        f'      <geom type="box" size="0.04 0.01 0.04" pos="0.05 -0.07 -0.08" {_vis("0.85 0.15 0.12 1")}/>',
        "    </body>",
        '    <body name="dry_ice_bin" pos="2.2 -4.0 0.35">',
        f'      <geom type="box" size="0.30 0.25 0.30" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.26 0.22 0.08" pos="0 0 0.15" {_vis("0.90 0.92 0.95 0.7")}/>',
        f'      <geom type="box" size="0.12 0.01 0.06" pos="0 -0.26 0.10" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        '    <body name="ultracentrifuge" pos="1.2 -4.8 0.65">',
        f'      <geom type="box" size="0.40 0.35 0.55" {_vis("0.82 0.84 0.88 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.22 0.04" pos="0 0 0.55" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="cylinder" size="0.18 0.25" pos="0 0 0.15" {_vis("0.70 0.72 0.75 1")}/>',
        f'      <geom type="box" size="0.10 0.01 0.06" pos="0 -0.36 0.30" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="superspeed_cent" pos="0.2 -4.8 0.60">',
        f'      <geom type="box" size="0.35 0.32 0.50" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.20 0.05" pos="0 0 0.50" {_vis("0.25 0.35 0.55 1")}/>',
        f'      <geom type="box" size="0.10 0.01 0.05" pos="0 -0.33 0.25" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _support_services_xml() -> str:
    """Autoclave alcove, glasswash, desk bay, pedestrians, utilities (batch 5)."""
    lines = [
        '    <!-- ===== Support services / aisle life (batch 5) ===== -->',
        '    <body name="autoclave_floor" pos="-6.0 -4.5 0.75">',
        f'      <geom type="box" size="0.45 0.40 0.70" {_vis("0.70 0.74 0.78 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.28 0.03" pos="0 -0.42 0.10" euler="1.57 0 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.12 0.02 0.08" pos="0.25 -0.42 0.45" {_vis("0.15 0.18 0.22 1")}/>',
        f'      <geom type="box" size="0.08 0.02 0.05" pos="-0.25 -0.42 0.50" {_vis("0.85 0.15 0.12 1")}/>',
        "    </body>",
        '    <body name="glasswash" pos="-6.0 -3.2 0.55">',
        f'      <geom type="box" size="0.40 0.32 0.45" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.32 0.02 0.30" pos="0 -0.34 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.25 0.20 0.08" pos="0 0 0.10" {_vis("0.70 0.85 0.95 0.4")}/>',
        "    </body>",
        '    <body name="media_prep_cart" pos="-6.0 -2.0 0.55">',
        f'      <geom type="box" size="0.30 0.25 0.015" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.30 0.25 0.015" pos="0 0 -0.35" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.015 0.40" pos="-0.25 -0.20 -0.15" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.015 0.40" pos="0.25 -0.20 -0.15" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.015 0.40" pos="-0.25 0.20 -0.15" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.015 0.40" pos="0.25 0.20 -0.15" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.08 0.05" pos="-0.10 0 0.05" {_vis("0.25 0.25 0.28 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.10" pos="0.12 0 0.10" {_vis("0.90 0.40 0.45 0.5")}/>',
        f'      <geom type="cylinder" size="0.04 0.10" pos="0.22 0 0.10" {_vis("0.40 0.70 0.45 0.5")}/>',
        "    </body>",
        '    <body name="desk_bay" pos="-6.2 2.5 0.40">',
        f'      <geom type="box" size="0.70 0.40 0.02" {_vis("0.85 0.75 0.55 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.04 0.38" pos="-0.60 -0.30 -0.40" {_vis("0.55 0.50 0.40 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.04 0.38" pos="0.60 -0.30 -0.40" {_vis("0.55 0.50 0.40 1",1,1)}/>',
        f'      <geom type="box" size="0.22 0.01 0.14" pos="-0.20 -0.25 0.20" {_vis("0.08 0.10 0.14 1")}/>',
        f'      <geom type="box" size="0.20 0.005 0.12" pos="-0.20 -0.24 0.20" {_vis("0.25 0.55 0.75 1")}/>',
        f'      <geom type="box" size="0.15 0.08 0.02" pos="0.25 0 0.03" {_vis("0.95 0.95 0.90 1")}/>',
        f'      <geom type="cylinder" size="0.18 0.03" pos="0 -0.70 -0.05" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        "    </body>",
        # Cable tray + gas stubs
        f'    <geom name="cable_tray_0" type="box" size="4.0 0.12 0.04" pos="0 2.0 2.75" {_vis("0.45 0.48 0.52 1")}/>',
        f'    <geom name="cable_tray_1" type="box" size="0.12 3.5 0.04" pos="-3.5 0 2.75" {_vis("0.45 0.48 0.52 1")}/>',
        f'    <geom name="gas_stub_co2" type="cylinder" size="0.025 0.15" pos="-3.6 3.2 1.80" {_vis("0.75 0.75 0.78 1")}/>',
        f'    <geom name="gas_stub_vac" type="cylinder" size="0.025 0.15" pos="-3.6 2.8 1.80" {_vis("0.55 0.55 0.58 1")}/>',
        f'    <geom name="vac_label" type="box" size="0.04 0.01 0.03" pos="-3.55 2.8 1.95" {_vis("0.95 0.85 0.15 1")}/>',
        # Floor aisle tape
        f'    <geom name="aisle_tape_y" type="box" size="0.04 4.5 0.004" pos="-0.5 0 0.01" {_vis("0.95 0.85 0.15 1")}/>',
        f'    <geom name="aisle_tape_x" type="box" size="3.5 0.04 0.004" pos="0.5 -0.5 0.01" {_vis("0.95 0.85 0.15 1")}/>',
        # EXIT sign
        '    <body name="exit_sign" pos="-5.2 3.9 2.30">',
        f'      <geom type="box" size="0.20 0.04 0.08" {_vis("0.15 0.55 0.25 1")}/>',
        f'      <geom type="box" size="0.16 0.01 0.05" pos="0 -0.05 0" {_vis("0.85 0.95 0.85 1")}/>',
        "    </body>",
        # Walking pedestrians in main aisle
        '    <body name="pedestrian_0" pos="-0.3 0.8 0.95">',
        f'      <geom type="box" size="0.15 0.08 0.25" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="sphere" size="0.08" pos="0 0 0.35" {_vis("0.75 0.60 0.50 1")}/>',
        f'      <geom type="capsule" size="0.03 0.14" pos="-0.08 0 -0.45" {_vis("0.20 0.25 0.45 1")}/>',
        f'      <geom type="capsule" size="0.03 0.14" pos="0.08 0 -0.45" {_vis("0.20 0.25 0.45 1")}/>',
        f'      <geom type="sphere" size="0.035" pos="-0.22 0.15 -0.10" {_vis("0.25 0.55 0.85 1")}/>',
        "    </body>",
        '    <body name="pedestrian_1" pos="1.2 -1.0 0.95">',
        f'      <geom type="box" size="0.15 0.08 0.25" {_vis("0.15 0.35 0.55 1")}/>',
        f'      <geom type="sphere" size="0.08" pos="0 0 0.35" {_vis("0.65 0.50 0.40 1")}/>',
        f'      <geom type="capsule" size="0.03 0.14" pos="-0.08 0 -0.45" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="capsule" size="0.03 0.14" pos="0.08 0 -0.45" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.05 0.04 0.08" pos="0.22 0.10 -0.05" {_vis("0.85 0.55 0.12 1")}/>',
        "    </body>",
        '    <body name="pedestrian_2" pos="-2.0 5.5 0.95">',
        f'      <geom type="box" size="0.14 0.08 0.24" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="sphere" size="0.075" pos="0 0 0.34" {_vis("0.70 0.55 0.45 1")}/>',
        f'      <geom type="ellipsoid" size="0.10 0.11 0.09" pos="0 0.02 0.32" {_vis("0.20 0.20 0.25 1")}/>',
        f'      <geom type="capsule" size="0.028 0.13" pos="-0.07 0 -0.42" {_vis("0.25 0.28 0.35 1")}/>',
        f'      <geom type="capsule" size="0.028 0.13" pos="0.07 0 -0.42" {_vis("0.25 0.28 0.35 1")}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _genomics_climate_xml() -> str:
    """Cold/warm/dark rooms + sequencers + HPLC/FPLC (batch 6)."""
    lines = [
        '    <!-- ===== Genomics / climate rooms (batch 6) ===== -->',
        # Walk-in cold room
        '    <body name="cold_room" pos="-6.5 4.5 1.20">',
        f'      <geom type="box" size="1.10 1.00 1.20" {_vis("0.85 0.90 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.50 0.04 1.00" pos="0 -1.05 0" {_vis("0.70 0.85 0.95 0.45")}/>',
        f'      <geom type="box" size="0.35 0.02 0.12" pos="0.40 -1.08 0.70" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="box" size="0.90 0.80 0.02" pos="0 0 -0.90" {_vis("0.75 0.80 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.80 0.20 0.40" pos="0 0.50 0" {_vis("0.88 0.89 0.91 1")}/>',  # AKTA in cold
        f'      <geom type="cylinder" size="0.04 0.15" pos="-0.40 0.50 0.20" {_vis("0.55 0.75 0.95 0.5")}/>',
        f'      <geom type="cylinder" size="0.04 0.15" pos="-0.20 0.50 0.20" {_vis("0.90 0.40 0.45 0.5")}/>',
        f'      <light pos="0 0 0.8" dir="0 0 -1" diffuse="0.5 0.6 0.75"/>',
        "    </body>",
        # Warm room
        '    <body name="warm_room" pos="-6.5 1.8 1.20">',
        f'      <geom type="box" size="0.90 0.80 1.20" {_vis("0.95 0.90 0.85 1",1,1)}/>',
        f'      <geom type="box" size="0.40 0.04 0.90" pos="0 -0.85 0" {_vis("0.90 0.70 0.50 0.45")}/>',
        f'      <geom type="box" size="0.35 0.30 0.40" pos="0 0.20 -0.40" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.08 0.12" pos="-0.15 0.20 -0.05" {_vis("0.85 0.90 0.95 0.4")}/>',
        f'      <geom type="cylinder" size="0.08 0.12" pos="0.15 0.20 -0.05" {_vis("0.85 0.90 0.95 0.4")}/>',
        f'      <light pos="0 0 0.8" dir="0 0 -1" diffuse="0.8 0.65 0.45"/>',
        "    </body>",
        # Darkroom
        '    <body name="darkroom" pos="-6.5 -0.5 1.20">',
        f'      <geom type="box" size="0.85 0.70 1.20" {_vis("0.25 0.22 0.28 1",1,1)}/>',
        f'      <geom type="box" size="0.35 0.04 0.90" pos="0 -0.75 0" {_vis("0.45 0.25 0.35 0.55")}/>',
        f'      <geom type="box" size="0.40 0.25 0.35" pos="0 0.10 -0.30" {_vis("0.55 0.55 0.58 1")}/>',  # X-Omat
        f'      <geom type="box" size="0.20 0.15 0.08" pos="0 0.10 0.15" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <light pos="0 0 0.5" dir="0 0 -1" diffuse="0.25 0.05 0.05"/>',
        "    </body>",
        # Sequencers
        '    <body name="sanger_3130" pos="5.5 5.8 0.70">',
        f'      <geom type="box" size="0.45 0.35 0.45" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.30 0.20 0.25" pos="0 0 0.25" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.12 0.01 0.08" pos="0 -0.36 0.20" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="cylinder" size="0.03 0.15" pos="0.30 0 0.20" {_vis("0.55 0.75 0.95 0.5")}/>',
        "    </body>",
        '    <body name="miseq" pos="4.3 5.8 0.55">',
        f'      <geom type="box" size="0.30 0.28 0.28" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.15 0.01 0.10" pos="0 -0.29 0.10" {_vis("0.15 0.55 0.85 1")}/>',
        f'      <geom type="box" size="0.10 0.08 0.05" pos="0 0 0.30" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        '    <body name="novaseq" pos="3.0 5.8 0.85">',
        f'      <geom type="box" size="0.55 0.45 0.70" {_vis("0.88 0.90 0.92 1",1,1)}/>',
        f'      <geom type="box" size="0.40 0.01 0.50" pos="0 -0.47 0.05" {_vis("0.55 0.75 0.90 0.35")}/>',
        f'      <geom type="box" size="0.20 0.15 0.15" pos="0 0 0.40" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.15 0.01 0.08" pos="0 -0.47 0.50" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        # HPLC / FPLC
        '    <body name="hplc" pos="1.5 5.8 0.70">',
        f'      <geom type="box" size="0.25 0.20 0.35" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.20 0.18 0.25" pos="0.40 0 0" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.03 0.20" pos="0.20 0.15 0.25" {_vis("0.55 0.75 0.95 0.5")}/>',
        f'      <geom type="box" size="0.08 0.01 0.05" pos="0 -0.21 0.20" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="fplc_akta" pos="0.3 5.8 0.75">',
        f'      <geom type="box" size="0.35 0.28 0.45" {_vis("0.95 0.95 0.96 1",1,1)}/>',
        f'      <geom type="box" size="0.25 0.01 0.20" pos="0 -0.29 0.15" {_vis("0.15 0.55 0.35 1")}/>',
        f'      <geom type="cylinder" size="0.035 0.18" pos="-0.15 0.10 0.30" {_vis("0.55 0.75 0.95 0.5")}/>',
        f'      <geom type="cylinder" size="0.035 0.18" pos="0.05 0.10 0.30" {_vis("0.90 0.40 0.45 0.5")}/>',
        f'      <geom type="box" size="0.12 0.10 0.15" pos="0.25 0 -0.10" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        '    <body name="bioanalyzer" pos="-0.8 5.7 0.50">',
        f'      <geom type="box" size="0.18 0.14 0.12" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.01 0.05" pos="0 -0.15 0.04" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="box" size="0.05 0.04 0.02" pos="0 0 0.13" {_vis("0.55 0.75 0.55 1")}/>',
        "    </body>",
        '    <body name="covaris" pos="-1.6 5.7 0.55">',
        f'      <geom type="box" size="0.22 0.18 0.20" {_vis("0.25 0.45 0.70 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.08 0.10" pos="0 0 0.15" {_vis("0.70 0.85 0.95 0.45")}/>',
        f'      <geom type="box" size="0.10 0.01 0.06" pos="0 -0.19 0.08" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="speedvac" pos="-2.4 5.6 0.50">',
        f'      <geom type="box" size="0.16 0.14 0.14" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.08 0.04" pos="0 0 0.16" {_vis("0.55 0.58 0.62 1")}/>',
        "    </body>",
        '    <body name="lyophilizer" pos="-3.2 5.6 0.65">',
        f'      <geom type="box" size="0.28 0.25 0.35" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.12 0.20" pos="0 0 0.25" {_vis("0.70 0.85 0.95 0.4")}/>',
        f'      <geom type="box" size="0.10 0.01 0.05" pos="0 -0.26 0.20" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="maldi_tof" pos="-4.2 5.5 0.70">',
        f'      <geom type="box" size="0.40 0.35 0.40" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.15 0.25" pos="0 0 0.35" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="box" size="0.20 0.15 0.20" pos="0.45 0 0" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        '    <body name="luminometer" pos="5.8 0.5 0.50">',
        f'      <geom type="box" size="0.20 0.16 0.14" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.10 0.08 0.02" pos="0 -0.10 0.02" {_vis("0.55 0.75 0.55 1")}/>',
        "    </body>",
        '    <body name="bioreactor" pos="5.0 0.4 0.65">',
        f'      <geom type="cylinder" size="0.12 0.25" {_vis("0.75 0.88 0.95 0.45",1,1)}/>',
        f'      <geom type="box" size="0.18 0.15 0.12" pos="0.25 0 0" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.03 0.15" pos="0 0 0.35" {_vis("0.55 0.58 0.62 1")}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _gowning_automation_xml() -> str:
    """PPE, cages, drop-off, LIMS, KingFisher, Hamilton (batch 7)."""
    lines = [
        '    <!-- ===== Gowning / automation densify (batch 7) ===== -->',
        '    <body name="ppe_station" pos="-5.5 3.5 1.10">',
        f'      <geom type="box" size="0.40 0.15 0.02" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.04 0.35" pos="-0.25 0 -0.20" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="box" size="0.08 0.04 0.35" pos="-0.10 0 -0.20" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="box" size="0.08 0.04 0.20" pos="0.10 0 -0.10" {_vis("0.25 0.55 0.85 1")}/>',
        f'      <geom type="box" size="0.10 0.08 0.08" pos="0.28 0 -0.30" {_vis("0.85 0.85 0.88 1")}/>',
        "    </body>",
        '    <body name="chemical_cage" pos="6.0 -0.8 0.90">',
        f'      <geom type="box" size="0.50 0.40 0.90" {_vis("0.55 0.58 0.62 0.35",1,1)}/>',
        f'      <geom type="box" size="0.48 0.02 0.85" pos="0 -0.42 0" {_vis("0.70 0.72 0.75 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.15" pos="-0.20 0 0.20" {_vis("0.35 0.20 0.10 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.15" pos="0.0 0 0.20" {_vis("0.85 0.15 0.12 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.15" pos="0.20 0 0.20" {_vis("0.15 0.45 0.30 1")}/>',
        "    </body>",
        '    <body name="biohazard_bag_rack" pos="-5.5 -4.0 0.55">',
        f'      <geom type="box" size="0.25 0.20 0.02" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.20 0.15 0.25" pos="0 0 0.20" {_vis("0.85 0.55 0.12 0.85")}/>',
        f'      <geom type="box" size="0.08 0.005 0.06" pos="0 -0.16 0.20" {_vis("0.95 0.85 0.10 1")}/>',
        "    </body>",
        '    <body name="dropoff_fridge" pos="5.8 5.0 0.45">',
        f'      <geom type="box" size="0.25 0.22 0.40" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.22 0.02 0.35" pos="0 -0.24 0" {_vis("0.80 0.82 0.85 1")}/>',
        f'      <geom type="box" size="0.12 0.01 0.06" pos="0 -0.25 0.25" {_vis("0.15 0.55 0.85 1")}/>',
        "    </body>",
        '    <body name="lims_desk" pos="4.5 6.5 0.40">',
        f'      <geom type="box" size="0.55 0.35 0.02" {_vis("0.85 0.80 0.70 1",1,1)}/>',
        f'      <geom type="box" size="0.20 0.01 0.13" pos="-0.15 -0.20 0.18" {_vis("0.08 0.10 0.14 1")}/>',
        f'      <geom type="box" size="0.18 0.005 0.11" pos="-0.15 -0.19 0.18" {_vis("0.25 0.55 0.75 1")}/>',
        f'      <geom type="box" size="0.12 0.08 0.02" pos="0.20 0 0.03" {_vis("0.12 0.12 0.14 1")}/>',
        f'      <geom type="cylinder" size="0.16 0.03" pos="0 -0.60 -0.05" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        "    </body>",
        '    <body name="sonication_chamber" pos="-5.0 5.5 0.60">',
        f'      <geom type="box" size="0.35 0.30 0.40" {_vis("0.45 0.48 0.55 1",1,1)}/>',
        f'      <geom type="box" size="0.28 0.01 0.30" pos="0 -0.31 0" {_vis("0.70 0.85 0.95 0.35")}/>',
        f'      <geom type="box" size="0.12 0.10 0.15" pos="0 0 0" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        '    <body name="floor_shaker" pos="-5.0 0.5 0.55">',
        f'      <geom type="box" size="0.40 0.35 0.40" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.35 0.30 0.05" pos="0 0 0.40" {_vis("0.25 0.28 0.30 1")}/>',
        f'      <geom type="cylinder" size="0.08 0.15" pos="-0.12 0 0.55" {_vis("0.85 0.90 0.95 0.4")}/>',
        f'      <geom type="cylinder" size="0.08 0.15" pos="0.12 0 0.55" {_vis("0.85 0.90 0.95 0.4")}/>',
        "    </body>",
        '    <body name="blue_pippin" pos="2.2 5.0 0.50">',
        f'      <geom type="box" size="0.20 0.16 0.14" {_vis("0.25 0.45 0.85 1",1,1)}/>',
        f'      <geom type="box" size="0.10 0.01 0.06" pos="0 -0.17 0.05" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="kingfisher" pos="1.4 5.0 0.52">',
        f'      <geom type="box" size="0.22 0.18 0.16" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.10 0.05" pos="0 0 0.18" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.08 0.06 0.02" pos="0 -0.12 0.02" {_vis("0.55 0.75 0.55 1")}/>',
        "    </body>",
        '    <body name="hamilton_star" pos="-0.2 4.8 0.70">',
        f'      <geom type="box" size="0.70 0.40 0.12" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.65 0.35 0.30" pos="0 0 0.35" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.02 0.30 0.02" pos="0 0 0.55" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.005" pos="-0.30 -0.05 0.14" {_vis("0.20 0.55 0.35 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.005" pos="-0.10 -0.05 0.14" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.005" pos="0.10 -0.05 0.14" {_vis("0.15 0.40 0.80 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.005" pos="0.30 -0.05 0.14" {_vis("0.85 0.90 0.95 1")}/>',
        "    </body>",
        '    <body name="fire_blanket" pos="-5.4 2.0 1.40">',
        f'      <geom type="box" size="0.20 0.06 0.25" {_vis("0.85 0.15 0.12 1")}/>',
        "    </body>",
        '    <body name="first_aid" pos="-5.4 2.5 1.50">',
        f'      <geom type="box" size="0.18 0.06 0.22" {_vis("0.95 0.95 0.96 1")}/>',
        f'      <geom type="box" size="0.08 0.01 0.08" pos="0 -0.07 0" {_vis("0.85 0.15 0.12 1")}/>',
        "    </body>",
        '    <body name="emergency_phone" pos="-5.4 3.0 1.40">',
        f'      <geom type="box" size="0.08 0.06 0.12" {_vis("0.85 0.15 0.12 1")}/>',
        f'      <geom type="cylinder" size="0.02 0.04" pos="0 -0.05 0" euler="1.57 0 0" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        '    <body name="solvent_waste_can" pos="5.5 -3.2 0.30">',
        f'      <geom type="cylinder" size="0.12 0.28" {_vis("0.85 0.15 0.12 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.13 0.03" pos="0 0 0.28" {_vis("0.75 0.75 0.78 1")}/>',
        "    </body>",
        '    <body name="step_stool" pos="2.5 4.0 0.20">',
        f'      <geom type="box" size="0.20 0.15 0.08" {_vis("0.55 0.40 0.25 1",1,1)}/>',
        f'      <geom type="box" size="0.20 0.15 0.08" pos="0 0.10 0.12" {_vis("0.55 0.40 0.25 1",1,1)}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _histology_radio_xml() -> str:
    """Paraffin, microtome, irradiator, scintillation, Typhoon (batch 8)."""
    lines = [
        '    <!-- ===== Histology / radio / scanners (batch 8) ===== -->',
        '    <body name="paraffin_embedder" pos="3.5 1.2 0.55">',
        f'      <geom type="box" size="0.30 0.25 0.22" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.10 0.05" pos="-0.10 0 0.20" {_vis("0.95 0.90 0.70 1")}/>',
        f'      <geom type="box" size="0.08 0.08 0.08" pos="0.15 0 0.15" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.10 0.01 0.05" pos="0 -0.26 0.10" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="microtome" pos="2.7 1.2 0.55">',
        f'      <geom type="box" size="0.20 0.18 0.22" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.06 0.05" pos="0 0 0.20" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.03 0.08" pos="0.15 0 0.10" euler="0 1.57 0" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        '    <body name="xray_irradiator" pos="1.8 1.0 0.75">',
        f'      <geom type="box" size="0.40 0.35 0.55" {_vis("0.55 0.58 0.65 1",1,1)}/>',
        f'      <geom type="box" size="0.30 0.01 0.35" pos="0 -0.36 0" {_vis("0.85 0.85 0.40 0.5")}/>',
        f'      <geom type="box" size="0.12 0.01 0.08" pos="0 -0.37 0.35" {_vis("0.95 0.85 0.15 1")}/>',
        f'      <geom type="box" size="0.15 0.12 0.15" pos="0 0 0" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        '    <body name="scintillation" pos="0.9 1.0 0.60">',
        f'      <geom type="box" size="0.30 0.25 0.35" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="box" size="0.15 0.01 0.10" pos="0 -0.26 0.15" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="cylinder" size="0.08 0.12" pos="0 0 0.25" {_vis("0.55 0.58 0.62 1")}/>',
        "    </body>",
        '    <body name="typhoon" pos="0.0 1.0 0.70">',
        f'      <geom type="box" size="0.45 0.40 0.40" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        f'      <geom type="box" size="0.35 0.01 0.25" pos="0 -0.42 0" {_vis("0.55 0.75 0.90 0.35")}/>',
        f'      <geom type="box" size="0.30 0.25 0.02" pos="0 0 -0.15" {_vis("0.85 0.90 0.95 0.5")}/>',
        f'      <light pos="0 0 0.3" dir="0 0 -1" diffuse="0.3 0.6 0.4"/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _plant_qc_xml() -> str:
    """Plant/insect, RI, more NGS QC (batch 9)."""
    lines = [
        '    <!-- ===== Plant / QC / more NGS (batch 9) ===== -->',
        '    <body name="growth_chamber" pos="6.0 4.0 0.85">',
        f'      <geom type="box" size="0.45 0.40 0.80" {_vis("0.88 0.90 0.92 1",1,1)}/>',
        f'      <geom type="box" size="0.38 0.01 0.65" pos="0 -0.42 0" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom type="box" size="0.35 0.04 0.02" pos="0 0 0.50" {_vis("0.75 0.25 0.85 1")}/>',
        f'      <geom type="ellipsoid" size="0.06 0.06 0.10" pos="-0.15 0 -0.20" {_vis("0.25 0.55 0.28 1")}/>',
        f'      <geom type="ellipsoid" size="0.06 0.06 0.10" pos="0.15 0 -0.20" {_vis("0.25 0.55 0.28 1")}/>',
        f'      <light pos="0 0 0.55" dir="0 0 -1" diffuse="0.7 0.3 0.8"/>',
        "    </body>",
        '    <body name="insectary" pos="6.0 2.8 0.70">',
        f'      <geom type="box" size="0.35 0.30 0.45" {_vis("0.75 0.88 0.95 0.35",1,1)}/>',
        f'      <geom type="box" size="0.30 0.01 0.35" pos="0 -0.32 0" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'      <geom type="box" size="0.12 0.10 0.12" pos="-0.10 0 -0.10" {_vis("0.95 0.90 0.70 1")}/>',
        f'      <geom type="box" size="0.12 0.10 0.12" pos="0.10 0 0.10" {_vis("0.95 0.90 0.70 1")}/>',
        "    </body>",
        '    <body name="ri_bench" pos="-3.5 -3.5 0.45">',
        f'      <geom type="box" size="0.70 0.35 0.02" {_vis("0.95 0.90 0.70 1",1,1)}/>',
        f'      <geom type="box" size="0.65 0.30 0.40" pos="0 0 -0.42" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.60 0.01 0.30" pos="0 -0.20 0.25" {_vis("0.75 0.88 0.95 0.35")}/>',
        f'      <geom type="box" size="0.15 0.02 0.08" pos="-0.50 -0.36 0.35" {_vis("0.95 0.85 0.15 1")}/>',
        f'      <geom type="box" size="0.08 0.05 0.10" pos="0.30 0 0.08" {_vis("0.25 0.55 0.35 1")}/>',
        "    </body>",
        '    <body name="geiger" pos="-3.2 -3.3 0.55">',
        f'      <geom type="box" size="0.06 0.04 0.08" {_vis("0.95 0.85 0.15 1")}/>',
        f'      <geom type="cylinder" size="0.02 0.08" pos="0.08 0 0" euler="0 1.2 0" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        '    <body name="fragment_analyzer" pos="0.5 5.0 0.55">',
        f'      <geom type="box" size="0.25 0.20 0.20" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.01 0.08" pos="0 -0.21 0.08" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        '    <body name="digital_pcr" pos="-0.5 5.0 0.52">',
        f'      <geom type="box" size="0.20 0.16 0.16" {_vis("0.25 0.55 0.75 1",1,1)}/>',
        f'      <geom type="box" size="0.10 0.01 0.06" pos="0 -0.17 0.05" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="epmotion" pos="-2.5 4.5 0.60">',
        f'      <geom type="box" size="0.45 0.30 0.10" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.40 0.25 0.25" pos="0 0 0.30" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.064 0.043 0.005" pos="-0.15 0 0.12" {_vis("0.20 0.55 0.35 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.005" pos="0.05 0 0.12" {_vis("0.95 0.85 0.25 1")}/>',
        "    </body>",
        '    <body name="labchip" pos="3.0 5.0 0.50">',
        f'      <geom type="box" size="0.18 0.14 0.12" {_vis("0.55 0.75 0.85 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.01 0.05" pos="0 -0.15 0.04" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="pacbio" pos="5.5 6.5 0.70">',
        f'      <geom type="box" size="0.40 0.35 0.40" {_vis("0.25 0.45 0.55 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.12 0.15" pos="0 0 0.35" {_vis("0.75 0.85 0.90 1")}/>',
        f'      <geom type="box" size="0.15 0.01 0.08" pos="0 -0.36 0.20" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        '    <body name="chromium_10x" pos="4.5 5.0 0.50">',
        f'      <geom type="box" size="0.18 0.16 0.14" {_vis("0.15 0.55 0.45 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.05 0.04" pos="0 0 0.16" {_vis("0.85 0.90 0.95 0.5")}/>',
        "    </body>",
        '    <body name="server_rack" pos="-6.5 6.2 1.00">',
        f'      <geom type="box" size="0.30 0.40 1.00" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        f'      <geom type="box" size="0.25 0.02 0.08" pos="0 -0.42 0.60" {_vis("0.15 0.55 0.25 1")}/>',
        f'      <geom type="box" size="0.25 0.02 0.08" pos="0 -0.42 0.40" {_vis("0.15 0.55 0.25 1")}/>',
        f'      <geom type="box" size="0.25 0.02 0.08" pos="0 -0.42 0.20" {_vis("0.85 0.55 0.15 1")}/>',
        "    </body>",
        '    <body name="label_printer" pos="3.8 6.3 0.48">',
        f'      <geom type="box" size="0.12 0.10 0.08" {_vis("0.85 0.86 0.88 1")}/>',
        f'      <geom type="box" size="0.08 0.02 0.04" pos="0 -0.08 0.02" {_vis("0.95 0.95 0.90 1")}/>',
        "    </body>",
        '    <body name="handwash_sink" pos="-5.8 3.2 0.45">',
        f'      <geom type="box" size="0.25 0.20 0.02" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.22 0.18 0.35" pos="0 0 -0.37" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.10 0.05" pos="0 0 0.02" {_vis("0.70 0.72 0.75 1")}/>',
        f'      <geom type="cylinder" size="0.012 0.10" pos="0 0.08 0.12" {_vis("0.75 0.78 0.82 1")}/>',
        "    </body>",
        '    <body name="uv_crosslinker" pos="3.2 0.3 0.55">',
        f'      <geom type="box" size="0.22 0.18 0.20" {_vis("0.25 0.28 0.35 1",1,1)}/>',
        f'      <geom type="box" size="0.18 0.01 0.12" pos="0 -0.19 0" {_vis("0.55 0.45 0.85 0.45")}/>',
        f'      <geom type="cylinder" size="0.015 0.15" pos="0 0 0.05" euler="0 1.57 0" {_vis("0.55 0.35 0.85 0.7")}/>',
        "    </body>",
        '    <body name="hyb_oven" pos="2.5 0.3 0.55">',
        f'      <geom type="box" size="0.20 0.18 0.22" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="box" size="0.16 0.01 0.16" pos="0 -0.19 0" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom type="cylinder" size="0.04 0.08" pos="0 0 0" {_vis("0.55 0.58 0.62 1")}/>',
        "    </body>",
        # Batch 10 densify (unique names — no collisions with earlier batches)
        '    <body name="gel_doc_2" pos="-1.8 0.4 0.70">',
        f'      <geom type="box" size="0.22 0.20 0.35" {_vis("0.15 0.15 0.18 1",1,1)}/>',
        f'      <geom type="box" size="0.18 0.01 0.22" pos="0 -0.21 0.05" {_vis("0.55 0.45 0.85 0.35")}/>',
        f'      <geom type="box" size="0.10 0.08 0.04" pos="0 0 0.38" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        '    <body name="blot_tank" pos="-1.2 0.4 0.45">',
        f'      <geom type="box" size="0.12 0.10 0.12" {_vis("0.85 0.90 0.95 0.45",1,1)}/>',
        f'      <geom type="box" size="0.08 0.06 0.10" pos="0.22 0 0.02" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        '    <body name="rocker" pos="-0.6 0.4 0.42">',
        f'      <geom type="box" size="0.14 0.12 0.04" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.10 0.01" pos="0 0 0.05" euler="0.25 0 0" {_vis("0.92 0.93 0.95 1")}/>',
        "    </body>",
        '    <body name="water_polisher" pos="6.0 -2.5 0.70">',
        f'      <geom type="box" size="0.18 0.16 0.35" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.10 0.20" pos="0.30 0 -0.10" {_vis("0.75 0.88 0.95 0.45")}/>',
        "    </body>",
        '    <body name="bench_autoclave" pos="5.2 -2.5 0.55">',
        f'      <geom type="box" size="0.22 0.20 0.22" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.12 0.02" pos="0 -0.22 0" euler="1.57 0 0" {_vis("0.55 0.58 0.62 1")}/>',
        "    </body>",
        '    <body name="cryostat_2" pos="-4.5 -1.5 0.70">',
        f'      <geom type="box" size="0.30 0.28 0.40" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="box" size="0.18 0.01 0.22" pos="0 -0.29 0.05" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom type="cylinder" size="0.06 0.04" pos="0 0 0.10" {_vis("0.75 0.78 0.82 1")}/>',
        "    </body>",
        '    <body name="microtome_2" pos="-3.7 -1.5 0.50">',
        f'      <geom type="box" size="0.16 0.14 0.12" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.06 0.04" pos="0 0 0.14" {_vis("0.85 0.86 0.88 1")}/>',
        "    </body>",
        '    <body name="slide_stainer" pos="-2.9 -1.5 0.55">',
        f'      <geom type="box" size="0.28 0.18 0.18" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.20 0.01 0.10" pos="0 -0.19 0.05" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        '    <body name="coverslipper" pos="-2.1 -1.5 0.52">',
        f'      <geom type="box" size="0.20 0.16 0.15" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="box" size="0.10 0.01 0.06" pos="0 -0.17 0.04" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        '    <body name="flam_cabinet" pos="-6.2 -2.0 0.70">',
        f'      <geom type="box" size="0.35 0.30 0.70" {_vis("0.95 0.85 0.15 1",1,1)}/>',
        f'      <geom type="box" size="0.30 0.02 0.55" pos="0 -0.32 0" {_vis("0.90 0.75 0.10 1")}/>',
        f'      <geom type="box" size="0.08 0.02 0.05" pos="0 -0.34 0.40" {_vis("0.15 0.15 0.18 1")}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _auto_qc_bay_xml() -> str:
    """Batch 11 — automated electrophoresis + HTS companions (walk-away preferred)."""
    lines = [
        '    <!-- ===== Automated QC / HTS bay (batch 11) ===== -->',
        # Compact 4150 TapeStation (254×510×415 mm) — clear of electroporator at 3.2,4.5
        '    <body name="tapestation_4150" pos="1.4 4.5 0.52">',
        f'      <geom type="box" size="0.127 0.255 0.208" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0 -0.26 0.08" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="box" size="0.04 0.005 0.05" pos="0.05 0 0.18" {_vis("0.55 0.78 0.55 1")}/>',
        "    </body>",
        # Bundled control laptop for TapeStation (USB)
        '    <body name="tapestation_laptop" pos="2.55 4.85 0.48">',
        f'      <geom type="box" size="0.18 0.12 0.015" {_vis("0.15 0.15 0.18 1",1,1)}/>',
        f'      <geom type="box" size="0.17 0.005 0.10" pos="0 -0.10 0.10" {_vis("0.12 0.14 0.18 1")}/>',
        f'      <geom type="box" size="0.15 0.002 0.09" pos="0 -0.09 0.10" {_vis("0.25 0.55 0.75 1")}/>',
        "    </body>",
        # QIAxcel Connect 372×572×408 mm → half 0.186×0.286×0.204
        '    <body name="qiaxcel_connect" pos="4.0 4.6 0.55">',
        f'      <geom type="box" size="0.186 0.286 0.204" {_vis("0.88 0.90 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.04 0.08" pos="0 -0.20 0.05" {_vis("0.75 0.88 0.95 0.45")}/>',
        f'      <geom type="box" size="0.10 0.01 0.05" pos="0 -0.30 0.12" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="cylinder" size="0.015 0.06" pos="-0.06 -0.18 0.05" {_vis("0.55 0.75 0.85 0.7")}/>',
        f'      <geom type="cylinder" size="0.015 0.06" pos="0.06 -0.18 0.05" {_vis("0.55 0.75 0.85 0.7")}/>',
        "    </body>",
        # 5200 Fragment Analyzer ≈ 36×51×61 cm → half 0.18×0.255×0.305
        '    <body name="fragment_analyzer_5200" pos="4.8 4.6 0.70">',
        f'      <geom type="box" size="0.18 0.255 0.305" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.08 0.06" pos="0 -0.15 0.10" {_vis("0.75 0.88 0.95 0.40")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0 -0.26 0.20" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="cylinder" size="0.02 0.08" pos="0.10 0 0.28" {_vis("0.55 0.75 0.85 0.7")}/>',
        "    </body>",
        # BluePippin automated size selection
        '    <body name="bluepippin" pos="0.6 4.5 0.50">',
        f'      <geom type="box" size="0.20 0.18 0.14" {_vis("0.15 0.35 0.65 1",1,1)}/>',
        f'      <geom type="box" size="0.10 0.01 0.05" pos="0 -0.19 0.06" {_vis("0.85 0.90 0.95 1")}/>',
        f'      <geom type="box" size="0.06 0.04 0.03" pos="0 0 0.16" {_vis("0.55 0.78 0.55 1")}/>',
        "    </body>",
        # QIAcube Connect spin-column robot
        '    <body name="qiacube_connect" pos="-2.0 4.5 0.70">',
        f'      <geom type="box" size="0.32 0.28 0.35" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.22 0.01 0.25" pos="0 -0.29 0.05" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom type="cylinder" size="0.08 0.10" pos="0 0 0.20" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0 -0.29 0.28" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        # Femto Pulse / ProteoAnalyzer class (large CE tower)
        '    <body name="femto_pulse" pos="5.2 5.8 0.90">',
        f'      <geom type="box" size="0.508 0.305 0.432" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="box" size="0.35 0.02 0.25" pos="0 -0.32 0.10" {_vis("0.70 0.85 0.95 0.35")}/>',
        f'      <geom type="box" size="0.15 0.08 0.06" pos="0.30 0 0.40" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0 -0.32 0.35" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        '    <body name="proteoanalyzer" pos="6.4 5.8 0.90">',
        f'      <geom type="box" size="0.508 0.305 0.432" {_vis("0.88 0.89 0.92 1",1,1)}/>',
        f'      <geom type="box" size="0.35 0.02 0.25" pos="0 -0.32 0.10" {_vis("0.55 0.70 0.90 0.40")}/>',
        f'      <geom type="box" size="0.12 0.08 0.05" pos="-0.25 0 0.40" {_vis("0.95 0.85 0.25 1")}/>',
        "    </body>",
        # Echo 650 acoustic ≈ 0.27×0.34×0.46 half
        '    <body name="echo_650" pos="-1.5 5.5 0.95">',
        f'      <geom type="box" size="0.270 0.342 0.463" {_vis("0.25 0.45 0.55 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.12 0.04" pos="0 0 0.48" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0 -0.35 0.30" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        # INTEGRA ASSIST PLUS — electronic pipette robot deck
        '    <body name="integra_assist_plus" pos="-2.8 5.2 0.55">',
        f'      <geom type="box" size="0.35 0.28 0.08" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.30 0.22 0.02" pos="0 0 0.10" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="box" size="0.04 0.04 0.18" pos="0.10 0 0.22" {_vis("0.15 0.45 0.85 1")}/>',
        f'      <geom type="cylinder" size="0.012 0.10" pos="0.10 0 0.05" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.006" pos="-0.15 0 0.14" {_vis("0.20 0.55 0.35 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.006" pos="-0.15 0.12 0.14" {_vis("0.95 0.85 0.25 1")}/>',
        "    </body>",
        '    <body name="biotek_el406" pos="-3.8 5.2 0.55">',
        f'      <geom type="box" size="0.28 0.22 0.18" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.01 0.06" pos="0 -0.23 0.08" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.008" pos="0 0 0.20" {_vis("0.85 0.88 0.92 1")}/>',
        "    </body>",
        '    <body name="biotek_multiflo" pos="-4.6 5.2 0.52">',
        f'      <geom type="box" size="0.22 0.18 0.14" {_vis("0.90 0.91 0.93 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.03 0.08" pos="0.12 0 0.18" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.006" pos="0 0 0.16" {_vis("0.20 0.55 0.35 1")}/>',
        "    </body>",
        '    <body name="plate_sealer_auto" pos="-5.3 5.2 0.50">',
        f'      <geom type="box" size="0.18 0.16 0.12" {_vis("0.25 0.28 0.32 1",1,1)}/>',
        f'      <geom type="box" size="0.10 0.08 0.04" pos="0 0 0.14" {_vis("0.55 0.40 0.25 1")}/>',
        "    </body>",
        '    <body name="plate_peeler_auto" pos="-5.9 5.2 0.48">',
        f'      <geom type="box" size="0.16 0.14 0.10" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="box" size="0.08 0.02 0.03" pos="0 -0.12 0.05" {_vis("0.95 0.85 0.15 1")}/>',
        "    </body>",
        '    <body name="liconic_stx" pos="1.0 6.2 1.10">',
        f'      <geom type="box" size="0.40 0.45 1.00" {_vis("0.85 0.86 0.88 1",1,1)}/>',
        f'      <geom type="box" size="0.30 0.02 0.70" pos="0 -0.47 0.10" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom type="box" size="0.08 0.02 0.05" pos="0 -0.49 0.70" {_vis("0.15 0.15 0.18 1")}/>',
        "    </body>",
        '    <body name="plate_hotel_lpx" pos="2.0 6.2 1.00">',
        f'      <geom type="box" size="0.35 0.40 0.95" {_vis("0.55 0.58 0.62 1",1,1)}/>',
        f'      <geom type="box" size="0.28 0.02 0.08" pos="0 -0.42 0.60" {_vis("0.85 0.88 0.92 1")}/>',
        f'      <geom type="box" size="0.28 0.02 0.08" pos="0 -0.42 0.30" {_vis("0.85 0.88 0.92 1")}/>',
        f'      <geom type="box" size="0.28 0.02 0.08" pos="0 -0.42 0.00" {_vis("0.85 0.88 0.92 1")}/>',
        "    </body>",
        '    <body name="cytation_biospa" pos="3.5 6.0 0.70">',
        f'      <geom type="box" size="0.35 0.30 0.35" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.08 0.12" pos="0 0 0.40" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.20 0.25 0.20" pos="0.45 0 0" {_vis("0.75 0.88 0.95 0.45",1,1)}/>',
        "    </body>",
        '    <body name="incucyte_sx5" pos="4.6 6.0 0.70">',
        f'      <geom type="box" size="0.40 0.35 0.40" {_vis("0.25 0.45 0.55 1",1,1)}/>',
        f'      <geom type="box" size="0.25 0.02 0.20" pos="0 -0.37 0.10" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom type="cylinder" size="0.06 0.08" pos="0 0 0.45" {_vis("0.15 0.15 0.18 1")}/>',
        "    </body>",
        '    <body name="absolute_q_dpcr" pos="0.2 5.5 0.55">',
        f'      <geom type="box" size="0.22 0.18 0.16" {_vis("0.15 0.55 0.75 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.05 0.04" pos="0 0 0.18" {_vis("0.85 0.90 0.95 0.5")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0 -0.19 0.06" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="opentrons_flex" pos="-0.8 4.8 0.60">',
        f'      <geom type="box" size="0.45 0.35 0.12" {_vis("0.95 0.95 0.96 1",1,1)}/>',
        f'      <geom type="box" size="0.40 0.30 0.35" pos="0 0 0.35" {_vis("0.85 0.88 0.92 0.35")}/>',
        f'      <geom type="box" size="0.08 0.06 0.20" pos="0.15 0 0.25" {_vis("0.15 0.45 0.85 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.006" pos="-0.20 0.10 0.14" {_vis("0.20 0.55 0.35 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.006" pos="-0.20 -0.05 0.14" {_vis("0.95 0.85 0.25 1")}/>',
        "    </body>",
        '    <body name="mosquito_xtal" pos="5.5 4.5 0.55">',
        f'      <geom type="box" size="0.30 0.25 0.15" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="box" size="0.20 0.02 0.08" pos="0 -0.20 0.10" {_vis("0.25 0.55 0.75 1")}/>',
        f'      <geom type="cylinder" size="0.02 0.12" pos="0.10 0 0.20" {_vis("0.55 0.58 0.62 1")}/>',
        "    </body>",
        '    <body name="chemidoc_mp" pos="-3.5 4.0 0.70">',
        f'      <geom type="box" size="0.28 0.25 0.35" {_vis("0.15 0.15 0.18 1",1,1)}/>',
        f'      <geom type="box" size="0.22 0.01 0.25" pos="0 -0.26 0.05" {_vis("0.55 0.45 0.85 0.35")}/>',
        f'      <geom type="box" size="0.12 0.10 0.05" pos="0 0 0.38" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        # Loose ScreenTape consumable on QC bench (visual cue)
        '    <body name="screentape_loose" pos="2.4 4.3 0.42">',
        f'      <geom type="box" size="0.045 0.004 0.055" {_vis("0.55 0.78 0.55 1")}/>',
        "    </body>",
        # Missing 4200 sibling (GAP had id; body was only 4150)
        '    <body name="tapestation_4200" pos="2.5 4.6 0.55">',
        f'      <geom type="box" size="0.22 0.26 0.22" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.10 0.01 0.05" pos="0 -0.27 0.10" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="box" size="0.05 0.005 0.06" pos="0.08 0 0.20" {_vis("0.55 0.78 0.55 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.006" pos="-0.12 0.10 0.24" {_vis("0.20 0.55 0.35 1")}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _analytics_bay_xml() -> str:
    """Batch 12 — MS / bioprocess / flow / NGS prep densify."""
    lines = [
        '    <!-- ===== Analytics / bioprocess bay (batch 12) ===== -->',
        '    <body name="orbitrap_ms" pos="7.2 3.5 0.90">',
        f'      <geom type="box" size="0.55 0.40 0.55" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.12 0.35" pos="0.50 0 0.10" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.20 0.01 0.15" pos="0 -0.42 0.25" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        '    <body name="hplc_stack" pos="7.2 2.4 0.70">',
        f'      <geom type="box" size="0.28 0.25 0.35" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.22 0.20 0.12" pos="0 0 0.40" {_vis("0.85 0.86 0.88 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.10" pos="0 0 0.58" {_vis("0.75 0.88 0.95 0.50")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0 -0.26 0.15" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        '    <body name="bioreactor_3l" pos="7.0 1.2 0.65">',
        f'      <geom type="cylinder" size="0.18 0.40" {_vis("0.85 0.90 0.95 0.45",1,1)}/>',
        f'      <geom type="cylinder" size="0.14 0.04" pos="0 0 0.44" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.025 0.18" pos="0.15 0 0.30" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="box" size="0.10 0.08 0.06" pos="0.30 0 0.20" {_vis("0.15 0.45 0.85 1")}/>',
        "    </body>",
        '    <body name="facs_aria" pos="7.0 0.0 0.75">',
        f'      <geom type="box" size="0.45 0.35 0.40" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.25 0.01 0.20" pos="0 -0.36 0.10" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom type="cylinder" size="0.08 0.15" pos="0.25 0 0.45" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        '    <body name="nmr_console" pos="7.0 -1.5 0.90">',
        f'      <geom type="cylinder" size="0.35 0.70" {_vis("0.75 0.78 0.82 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.40 0.08" pos="0 0 0.75" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.25 0.20 0.35" pos="0.70 0 -0.20" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        '    <body name="plate_reader_synergy" pos="5.8 -0.5 0.50">',
        f'      <geom type="box" size="0.28 0.24 0.16" {_vis("0.88 0.89 0.91 1",1,1)}/>',
        f'      <geom type="box" size="0.12 0.01 0.06" pos="0 -0.25 0.06" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.008" pos="0 0 0.18" {_vis("0.85 0.88 0.92 1")}/>',
        "    </body>",
        '    <body name="qpcr_qs5" pos="5.0 -0.5 0.50">',
        f'      <geom type="box" size="0.22 0.20 0.16" {_vis("0.15 0.55 0.75 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.06 0.04" pos="0 0 0.18" {_vis("0.85 0.90 0.95 0.5")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0 -0.21 0.06" {_vis("0.15 0.25 0.40 1")}/>',
        "    </body>",
        '    <body name="nanodrop_one" pos="4.4 -0.5 0.45">',
        f'      <geom type="box" size="0.10 0.12 0.08" {_vis("0.92 0.93 0.95 1",1,1)}/>',
        f'      <geom type="box" size="0.04 0.03 0.02" pos="0 0 0.10" {_vis("0.15 0.45 0.85 1")}/>',
        "    </body>",
        '    <body name="covaris_shear" pos="3.6 -0.5 0.50">',
        f'      <geom type="box" size="0.18 0.16 0.14" {_vis("0.25 0.45 0.55 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.05 0.08" pos="0 0 0.18" {_vis("0.75 0.88 0.95 0.50")}/>',
        f'      <geom type="box" size="0.06 0.01 0.03" pos="0 -0.17 0.05" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
    ]
    return "\n".join(lines)


def _room_shell_xml() -> str:
    return "\n".join([
        '    <!-- ===== Room shell (luxury core framing) ===== -->',
        f'    <geom name="floor" type="plane" size="8 7 0.05" material="epoxyfloor"/>',
        # Soft cove base along walls
        f'    <geom name="cove_back" type="box" size="8.0 0.06 0.04" pos="0 6.72 0.04" {_vis("0.72 0.74 0.76 1")}/>',
        f'    <geom name="cove_front" type="box" size="8.0 0.06 0.04" pos="0 -5.42 0.04" {_vis("0.72 0.74 0.76 1")}/>',
        f'    <geom name="wall_back" type="box" size="8.0 0.08 1.40" pos="0 6.8 1.40" {_vis("0.96 0.96 0.97 1",1,1)}/>',
        f'    <geom name="wall_front" type="box" size="8.0 0.08 1.40" pos="0 -5.5 1.40" {_vis("0.96 0.96 0.97 1",1,1)}/>',
        f'    <geom name="wall_left" type="box" size="0.08 6.5 1.40" pos="-7.0 0.5 1.40" {_vis("0.96 0.96 0.97 1",1,1)}/>',
        f'    <geom name="wall_right" type="box" size="0.08 6.5 1.40" pos=" 6.5 0.5 1.40" {_vis("0.96 0.96 0.97 1",1,1)}/>',
        # Frosted window panels (img1 right wall)
        f'    <geom name="frost_win_0" type="box" size="0.04 0.35 0.90" pos="6.35 1.5 1.20" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'    <geom name="frost_win_1" type="box" size="0.04 0.35 0.90" pos="6.35 0.5 1.20" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'    <geom name="frost_win_2" type="box" size="0.04 0.35 0.90" pos="6.35 -0.5 1.20" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'    <geom name="window_back" type="box" size="2.2 0.04 0.80" pos="0 6.7 1.50" {_vis("0.70 0.85 0.95 0.35")}/>',
        f'    <geom name="biohazard_sign_wall" type="box" size="0.12 0.02 0.12" pos="-4.8 6.7 1.80" {_vis("0.95 0.75 0.10 1")}/>',
        f'    <geom name="tc_sign" type="box" size="0.25 0.02 0.08" pos="-3.5 5.15 2.0" {_vis("0.15 0.45 0.75 1")}/>',
        # Soft key + fill (warmer, less flat)
        '    <light pos="0 0 3.4" dir="0 0 -1" directional="true" diffuse="0.78 0.76 0.72" ambient="0.18 0.18 0.20"/>',
        '    <light pos="-2.5 2.5 2.6" diffuse="0.55 0.58 0.65"/>',
        '    <light pos="2.5 -1.5 2.4" diffuse="0.50 0.48 0.42"/>',
        '    <light pos="-3 5.5 2.9" diffuse="0.45 0.55 0.62"/>',
        '    <light pos="1.5 1.0 2.2" diffuse="0.35 0.40 0.48"/>',
        # Hero framing — tight on core island / TC, not outer sprawl
        '    <camera name="overview" pos="2.8 -2.8 2.4" xyaxes="1 0.9 0 -0.32 0.35 1"/>',
        '    <camera name="hero_bench" pos="1.1 -1.35 1.15" xyaxes="0.85 0.55 0 -0.2 0.3 1"/>',
        '    <camera name="hero_tc" pos="-2.0 3.8 1.85" xyaxes="0.55 0.85 0 -0.25 0.15 1"/>',
        '    <camera name="island" pos="1.2 -1.8 1.6" xyaxes="1 0.6 0 -0.2 0.3 1"/>',
        '    <camera name="culture" pos="1.5 0.8 1.5" xyaxes="0 1 0 -0.3 0 1"/>',
        '    <camera name="equipment" pos="-1.0 1.5 2.2" xyaxes="1 0.2 0 -0.1 0.3 1"/>',
        '    <camera name="cold" pos="2.5 -2.5 2.0" xyaxes="1 0.5 0 -0.2 0.3 1"/>',
        '    <camera name="tc_suite" pos="-0.5 4.2 2.4" xyaxes="0 1 0 -0.25 0 1"/>',
        '    <camera name="molbio" pos="-2.0 -2.5 2.0" xyaxes="1 0.3 0 -0.15 0.3 1"/>',
        '    <camera name="imaging" pos="3.0 2.5 2.5" xyaxes="1 0.4 0 -0.2 0.3 1"/>',
        '    <camera name="freezer_farm" pos="3.5 -2.5 2.2" xyaxes="1 0.2 0 -0.15 0.3 1"/>',
        '    <camera name="genomics" pos="2.0 3.5 2.5" xyaxes="1 0.5 0 -0.2 0.3 1"/>',
        '    <camera name="climate" pos="-4.0 2.5 2.5" xyaxes="0 1 0 -0.25 0 1"/>',
        '    <camera name="histology" pos="2.0 -0.5 2.0" xyaxes="1 0.3 0 -0.15 0.3 1"/>',
    ])


def _luxury_core_xml() -> str:
    """Batch 13 — finishes, glassware, lighting, hero bench density."""
    import math

    lines = [
        '    <!-- ===== Luxury core densify (batch 13) ===== -->',
    ]
    # Ceiling LED panels (bright rectangles + local lights)
    for i, (x, y) in enumerate((
        (-3.0, 4.5), (-0.5, 4.5), (2.0, 4.5), (4.0, 4.5),
        (-3.0, 1.5), (-0.5, 1.5), (2.0, 1.5),
        (-3.0, -1.5), (0.5, -1.5), (3.0, -1.5),
        (-2.0, -3.5), (1.5, -3.5),
    )):
        lines += [
            f'    <body name="led_panel_{i}" pos="{x:.2f} {y:.2f} 2.72">',
            f'      <geom type="box" size="0.55 0.35 0.03" {_vis("0.98 0.98 0.95 1")}/>',
            f'      <geom type="box" size="0.50 0.30 0.01" pos="0 0 -0.03" {_vis("0.95 0.95 0.88 1")}/>',
            f'      <light pos="0 0 -0.15" dir="0 0 -1" diffuse="0.35 0.35 0.32" cutoff="50"/>',
            "    </body>",
        ]
    # HEPA supply boxes
    for i, (x, y) in enumerate(((-4.0, 5.5), (3.5, 5.5), (0.0, -0.5))):
        lines += [
            f'    <body name="hepa_box_{i}" pos="{x:.2f} {y:.2f} 2.65">',
            f'      <geom type="box" size="0.40 0.40 0.12" {_vis("0.88 0.89 0.91 1")}/>',
            f'      <geom type="box" size="0.34 0.34 0.02" pos="0 0 -0.10" {_vis("0.75 0.78 0.82 1")}/>',
            "    </body>",
        ]
    # Overhead cable tray along aisle
    lines += [
        '    <body name="cable_tray_main" pos="0.5 1.0 2.45">',
        f'      <geom type="box" size="5.5 0.12 0.04" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="5.5 0.01 0.06" pos="0 -0.12 0" {_vis("0.45 0.48 0.52 1")}/>',
        f'      <geom type="box" size="5.5 0.01 0.06" pos="0 0.12 0" {_vis("0.45 0.48 0.52 1")}/>',
        "    </body>",
    ]
    # Island glassware tree — sits ON black epoxy top (island z≈0.47)
    lines += [
        '    <body name="glassware_tree" pos="0.45 0.12 0.48">',
        f'      <geom type="cylinder" size="0.025 0.02" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.012 0.18" pos="0 0 0.18" {_vis("0.70 0.72 0.75 1")}/>',
        f'      <geom type="cylinder" size="0.07 0.008" pos="0 0 0.36" {_vis("0.70 0.72 0.75 1")}/>',
    ]
    flask_colors = (
        "0.20 0.45 0.85 0.65", "0.85 0.25 0.20 0.65", "0.25 0.70 0.35 0.65",
        "0.90 0.75 0.15 0.65", "0.55 0.25 0.70 0.65", "0.15 0.15 0.18 0.65",
    )
    for i, rgba in enumerate(flask_colors):
        ang = i * (math.pi * 2 / 6)
        fx = 0.14 * math.cos(ang)
        fy = 0.14 * math.sin(ang)
        lines += [
            f'      <geom type="cylinder" size="0.028 0.055" pos="{fx:.3f} {fy:.3f} 0.06" {_vis("0.88 0.92 0.96 0.30")}/>',
            f'      <geom type="cylinder" size="0.022 0.035" pos="{fx:.3f} {fy:.3f} 0.04" {_vis(rgba)}/>',
            f'      <geom type="cylinder" size="0.010 0.03" pos="{fx:.3f} {fy:.3f} 0.13" {_vis("0.88 0.92 0.96 0.40")}/>',
        ]
    lines.append("    </body>")
    # Reagent bottle row on island (amber / clear / blue)
    bottle_rgba = (
        "0.55 0.28 0.08 0.85", "0.85 0.90 0.95 0.45", "0.15 0.35 0.75 0.70",
        "0.90 0.90 0.92 0.50", "0.70 0.15 0.15 0.75", "0.20 0.55 0.30 0.70",
        "0.55 0.28 0.08 0.85", "0.15 0.15 0.18 0.80",
    )
    lines.append('    <body name="reagent_row_island" pos="-0.35 -0.15 0.48">')
    for i, rgba in enumerate(bottle_rgba):
        bx = -0.35 + i * 0.09
        lines += [
            f'      <geom type="cylinder" size="0.028 0.06" pos="{bx:.2f} 0 0.06" {_vis(rgba)}/>',
            f'      <geom type="cylinder" size="0.022 0.015" pos="{bx:.2f} 0 0.13" {_vis("0.25 0.25 0.28 1")}/>',
        ]
    lines.append("    </body>")
    # Pipette carousel + tip towers on island surface
    lines += [
        '    <body name="pipette_carousel_lux" pos="-0.55 0.18 0.48">',
        f'      <geom type="cylinder" size="0.11 0.015" {_vis("0.18 0.20 0.24 1")}/>',
        f'      <geom type="cylinder" size="0.018 0.06" pos="0 0 0.06" {_vis("0.55 0.58 0.62 1")}/>',
    ]
    for i in range(6):
        ang = i * (math.pi * 2 / 6)
        px = 0.07 * math.cos(ang)
        py = 0.07 * math.sin(ang)
        tip = ("0.15 0.45 0.85 1", "0.85 0.45 0.15 1", "0.25 0.70 0.35 1")[i % 3]
        lines.append(
            f'      <geom type="capsule" size="0.010 0.08" pos="{px:.3f} {py:.3f} 0.14" '
            f'{_vis(tip)}/>'
        )
    lines.append("    </body>")
    for i, x in enumerate((-0.85, -0.70, -0.55)):
        tip_c = ("0.95 0.85 0.25 1", "0.25 0.65 0.85 1", "0.85 0.45 0.55 1")[i]
        lines += [
            f'    <body name="tip_tower_{i}" pos="{x:.2f} 0.28 0.48">',
            f'      <geom type="box" size="0.055 0.055 0.07" {_vis(tip_c)}/>',
            f'      <geom type="box" size="0.050 0.050 0.008" pos="0 0 0.08" {_vis("0.12 0.12 0.14 1")}/>',
            "    </body>",
        ]
    # Under-cabinet LED strip along island front edge
    lines += [
        '    <body name="uc_led_island" pos="0.0 -0.38 0.72">',
        f'      <geom type="box" size="0.85 0.012 0.008" {_vis("0.98 0.96 0.82 1")}/>',
        f'      <light pos="0 0.05 -0.08" dir="0 0.3 -1" diffuse="0.40 0.38 0.30" cutoff="45"/>',
        "    </body>",
    ]
    # Stainless sink + gooseneck on black bench
    lines += [
        '    <body name="lux_sink" pos="-1.5 -2.0 0.48">',
        f'      <geom type="box" size="0.28 0.22 0.02" {_vis("0.72 0.75 0.78 1")}/>',
        f'      <geom type="box" size="0.18 0.14 0.04" pos="0 0 -0.03" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.015 0.08" pos="0.12 0.10 0.08" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="capsule" size="0.012 0.06" pos="0.04 0.10 0.14" euler="0 1.2 0" {_vis("0.75 0.78 0.82 1")}/>',
        "    </body>",
    ]
    # Wall solvent cabinet (amber bottles behind glass)
    lines += [
        '    <body name="solvent_cabinet_lux" pos="-6.55 2.2 1.20">',
        f'      <geom type="box" size="0.18 0.45 0.55" {_vis("0.88 0.55 0.15 1")}/>',
        f'      <geom type="box" size="0.02 0.40 0.48" pos="0.18 0 0" {_vis("0.55 0.75 0.90 0.30")}/>',
    ]
    for i in range(6):
        by = -0.28 + (i % 3) * 0.28
        bz = -0.25 + (i // 3) * 0.35
        lines.append(
            f'      <geom type="cylinder" size="0.04 0.08" pos="0 {by:.2f} {bz:.2f}" '
            f'{_vis("0.55 0.28 0.08 0.85")}/>'
        )
    lines.append("    </body>")
    # Dual monitor write-up
    lines += [
        '    <body name="dual_monitor_arm" pos="-4.2 2.8 0.95">',
        f'      <geom type="box" size="0.55 0.30 0.02" {_vis("0.85 0.75 0.55 1")}/>',
        f'      <geom type="cylinder" size="0.02 0.12" pos="0 -0.05 0.14" {_vis("0.35 0.38 0.42 1")}/>',
        f'      <geom type="box" size="0.22 0.01 0.14" pos="-0.18 -0.12 0.28" {_vis("0.08 0.10 0.14 1")}/>',
        f'      <geom type="box" size="0.20 0.005 0.12" pos="-0.18 -0.11 0.28" {_vis("0.25 0.55 0.75 1")}/>',
        f'      <geom type="box" size="0.22 0.01 0.14" pos="0.18 -0.12 0.28" {_vis("0.08 0.10 0.14 1")}/>',
        f'      <geom type="box" size="0.20 0.005 0.12" pos="0.18 -0.11 0.28" {_vis("0.25 0.55 0.75 1")}/>',
        f'      <geom type="box" size="0.18 0.08 0.01" pos="0 0.05 0.03" {_vis("0.15 0.15 0.18 1")}/>',
        "    </body>",
    ]
    # Gas manifold with regulators
    lines += [
        '    <body name="gas_manifold_lux" pos="-6.7 0.5 1.40">',
        f'      <geom type="box" size="0.04 0.55 0.08" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.05 0.04" pos="0.08 -0.25 0" euler="0 1.57 0" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="cylinder" size="0.05 0.04" pos="0.08 0.00 0" euler="0 1.57 0" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="cylinder" size="0.05 0.04" pos="0.08 0.25 0" euler="0 1.57 0" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="cylinder" size="0.025 0.08" pos="0.18 -0.25 0" euler="0 1.57 0" {_vis("0.35 0.55 0.85 1")}/>',
        f'      <geom type="cylinder" size="0.025 0.08" pos="0.18 0.25 0" euler="0 1.57 0" {_vis("0.85 0.35 0.25 1")}/>',
        "    </body>",
    ]
    # Glass-door fridge with vial rows
    lines += [
        '    <body name="glass_door_fridge" pos="4.8 -3.8 0.95">',
        f'      <geom type="box" size="0.35 0.30 0.95" {_vis("0.88 0.90 0.93 1")}/>',
        f'      <geom type="box" size="0.30 0.02 0.85" pos="0 -0.32 0" {_vis("0.55 0.75 0.90 0.35")}/>',
        f'      <geom type="box" size="0.28 0.22 0.015" pos="0 0 -0.40" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="box" size="0.28 0.22 0.015" pos="0 0 0.10" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="box" size="0.28 0.22 0.015" pos="0 0 0.55" {_vis("0.75 0.78 0.82 1")}/>',
    ]
    for i in range(12):
        vx = -0.18 + (i % 4) * 0.12
        vz = -0.25 + (i // 4) * 0.35
        lines.append(
            f'      <geom type="cylinder" size="0.015 0.04" pos="{vx:.2f} -0.05 {vz:.2f}" '
            f'{_vis("0.75 0.88 0.95 0.55")}/>'
        )
    lines += [
        f'      <light pos="0 -0.1 0.7" dir="0 0 -1" diffuse="0.25 0.40 0.55" cutoff="35"/>',
        "    </body>",
    ]
    # Dense tube rack rows on molbio bench
    lines += [
        '    <body name="tube_rack_lux_a" pos="-2.2 -3.2 0.48">',
        f'      <geom type="box" size="0.14 0.10 0.02" {_vis("0.95 0.85 0.25 1")}/>',
    ]
    for i in range(24):
        tx = -0.10 + (i % 8) * 0.028
        ty = -0.06 + (i // 8) * 0.05
        lines.append(
            f'      <geom type="cylinder" size="0.008 0.035" pos="{tx:.3f} {ty:.3f} 0.05" '
            f'{_vis("0.70 0.85 0.95 0.50")}/>'
        )
    lines.append("    </body>")
    # SBS plate stack on island
    lines += [
        '    <body name="plate_stack_lux" pos="0.8 0.2 0.50">',
    ]
    for i in range(5):
        lines.append(
            f'      <geom type="box" size="0.064 0.043 0.006" pos="0 0 {0.02 + i * 0.014:.3f}" '
            f'{_vis("0.20 0.55 0.35 1")}/>'
        )
    lines.append("    </body>")
    return "\n".join(lines)


def _experiment_bay_xml() -> str:
    """Batch 14 — hands-on experimental workflow densify."""
    import math

    lines = [
        '    <!-- ===== Experiment workflow densify (batch 14) ===== -->',
        # --- PCR setup on mobile / molbio corridor ---
        '    <body name="pcr_setup_b14" pos="0.35 -3.35 0.48">',
        f'      <geom type="box" size="0.18 0.14 0.04" {_vis("0.45 0.72 0.90 0.55")}/>',  # ice bucket
        f'      <geom type="box" size="0.16 0.12 0.01" pos="0 0 0.04" {_vis("0.92 0.95 0.98 0.85")}/>',
    ]
    for i in range(12):
        tx = -0.10 + (i % 6) * 0.04
        ty = -0.04 + (i // 6) * 0.06
        lines.append(
            f'      <geom type="cylinder" size="0.006 0.025" pos="{tx:.3f} {ty:.3f} 0.07" '
            f'{_vis("0.70 0.88 0.95 0.55")}/>'
        )
    lines += [
        f'      <geom type="box" size="0.06 0.04 0.015" pos="0.22 0.05 0.02" {_vis("0.15 0.45 0.85 1")}/>',  # cold block
        f'      <geom type="box" size="0.05 0.035 0.02" pos="0.22 -0.08 0.02" {_vis("0.95 0.55 0.20 1")}/>',  # master mix
        "    </body>",
        '    <body name="pcr_strips_b14" pos="0.70 -3.25 0.50">',
        f'      <geom type="box" size="0.08 0.03 0.008" {_vis("0.88 0.90 0.92 1")}/>',
    ]
    for i in range(8):
        lines.append(
            f'      <geom type="cylinder" size="0.005 0.012" pos="{-0.06 + i * 0.017:.3f} 0 0.02" '
            f'{_vis("0.75 0.88 0.95 0.50")}/>'
        )
    lines += [
        "    </body>",
        # --- Gel electrophoresis run station ---
        '    <body name="gel_tank_b14" pos="1.6 -3.4 0.48">',
        f'      <geom type="box" size="0.20 0.14 0.06" {_vis("0.75 0.88 0.95 0.45")}/>',
        f'      <geom type="box" size="0.16 0.10 0.01" pos="0 0 0.05" {_vis("0.20 0.55 0.35 0.70")}/>',  # agarose
        f'      <geom type="box" size="0.14 0.008 0.03" pos="0 -0.05 0.08" {_vis("0.85 0.86 0.88 1")}/>',  # comb
        f'      <geom type="box" size="0.08 0.06 0.10" pos="0.32 0 0.05" {_vis("0.15 0.15 0.18 1")}/>',  # power
        f'      <geom type="box" size="0.03 0.02 0.015" pos="0.32 -0.05 0.12" {_vis("0.95 0.25 0.20 1")}/>',
        f'      <geom type="box" size="0.03 0.02 0.015" pos="0.32 0.05 0.12" {_vis("0.20 0.45 0.95 1")}/>',
        "    </body>",
        '    <body name="tbe_bottles_b14" pos="2.1 -3.5 0.52">',
        f'      <geom type="cylinder" size="0.035 0.08" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'      <geom type="cylinder" size="0.028 0.02" pos="0 0 0.10" {_vis("0.25 0.45 0.75 1")}/>',
        f'      <geom type="cylinder" size="0.035 0.08" pos="0.10 0 0" {_vis("0.55 0.28 0.08 0.80")}/>',
        f'      <geom type="cylinder" size="0.028 0.02" pos="0.10 0 0.10" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # --- SDS-PAGE mini tank ---
        '    <body name="sds_page_b14" pos="-1.2 -3.6 0.52">',
        f'      <geom type="box" size="0.12 0.10 0.14" {_vis("0.70 0.85 0.95 0.40")}/>',
        f'      <geom type="box" size="0.08 0.01 0.10" pos="0 -0.05 0" {_vis("0.85 0.88 0.90 0.55")}/>',
        f'      <geom type="box" size="0.10 0.08 0.12" pos="0.28 0 0" {_vis("0.18 0.18 0.20 1")}/>',
        f'      <geom type="box" size="0.04 0.02 0.02" pos="0.28 -0.07 0.08" {_vis("0.95 0.85 0.15 1")}/>',
        "    </body>",
    ]
    for i in range(3):
        lines += [
            f'    <body name="gel_cassette_b14_{i}" pos="{-0.85 + i * 0.08:.2f} -3.75 0.50">',
            f'      <geom type="box" size="0.03 0.005 0.05" {_vis("0.75 0.88 0.95 0.50")}/>',
            f'      <geom type="box" size="0.028 0.003 0.045" pos="0 0.006 0" {_vis("0.20 0.55 0.35 0.60")}/>',
            "    </body>",
        ]
    # --- Cell / media prep cart ---
    lines += [
        '    <body name="cell_prep_b14" pos="-3.2 1.0 0.55">',
        f'      <geom type="box" size="0.40 0.28 0.02" {_vis("0.12 0.12 0.14 1")}/>',
        f'      <geom type="box" size="0.38 0.26 0.30" pos="0 0 -0.32" {_vis("0.72 0.74 0.76 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="-0.30 -0.20 -0.62" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="0.30 -0.20 -0.62" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="-0.30 0.20 -0.62" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.03" pos="0.30 0.20 -0.62" {_vis("0.20 0.20 0.22 1")}/>',
    ]
    media_c = (
        "0.85 0.55 0.25 0.70", "0.25 0.65 0.45 0.65", "0.90 0.90 0.70 0.55",
        "0.55 0.75 0.90 0.55",
    )
    for i, rgba in enumerate(media_c):
        lines += [
            f'      <geom type="cylinder" size="0.035 0.07" pos="{-0.22 + i * 0.14:.2f} 0.08 0.08" {_vis(rgba)}/>',
            f'      <geom type="cylinder" size="0.028 0.015" pos="{-0.22 + i * 0.14:.2f} 0.08 0.16" {_vis("0.85 0.86 0.88 1")}/>',
        ]
    # serological pipette tray
    lines += [
        f'      <geom type="box" size="0.16 0.05 0.02" pos="-0.10 -0.12 0.03" {_vis("0.95 0.95 0.92 1")}/>',
    ]
    for i in range(5):
        lines.append(
            f'      <geom type="capsule" size="0.006 0.12" pos="{-0.12 + i * 0.05:.2f} -0.12 0.08" '
            f'euler="0 1.2 0" {_vis("0.85 0.90 0.95 0.55")}/>'
        )
    lines += [
        f'      <geom type="cylinder" size="0.05 0.08" pos="0.25 -0.10 0.09" {_vis("0.75 0.88 0.95 0.40")}/>',  # aspirator
        f'      <geom type="cylinder" size="0.015 0.06" pos="0.25 -0.10 0.20" {_vis("0.55 0.58 0.62 1")}/>',
        "    </body>",
        # --- Sample prep clutter on black bench ---
        '    <body name="sample_prep_b14" pos="1.0 -2.0 0.50">',
        f'      <geom type="cylinder" size="0.08 0.06" {_vis("0.55 0.72 0.88 0.55")}/>',  # ice bucket round
        f'      <geom type="cylinder" size="0.07 0.01" pos="0 0 0.06" {_vis("0.92 0.95 0.98 0.80")}/>',
    ]
    for i in range(8):
        ang = i * (math.pi / 4)
        sx = 0.04 * math.cos(ang)
        sy = 0.04 * math.sin(ang)
        lines.append(
            f'      <geom type="cylinder" size="0.006 0.02" pos="{sx:.3f} {sy:.3f} 0.08" '
            f'{_vis("0.70 0.85 0.95 0.55")}/>'
        )
    lines += [
        f'      <geom type="cylinder" size="0.04 0.03" pos="0.18 0 0.02" {_vis("0.25 0.28 0.32 1")}/>',  # vortex pad
        f'      <geom type="box" size="0.03 0.02 0.04" pos="0.28 0.08 0.03" {_vis("0.90 0.90 0.92 1")}/>',  # timer
        f'      <geom type="cylinder" size="0.025 0.03" pos="0.28 -0.08 0.03" {_vis("0.15 0.45 0.85 1")}/>',  # marker cup
        "    </body>",
        '    <body name="kimwipe_stack_b14" pos="1.35 -1.85 0.50">',
        f'      <geom type="box" size="0.06 0.05 0.04" {_vis("0.15 0.35 0.75 1")}/>',
        f'      <geom type="box" size="0.055 0.045 0.01" pos="0 0 0.05" {_vis("0.95 0.95 0.96 1")}/>',
        "    </body>",
        # --- Waste trio ---
        '    <body name="biohaz_bin_b14" pos="-0.5 -4.5 0.35">',
        f'      <geom type="cylinder" size="0.14 0.28" {_vis("0.92 0.75 0.15 1")}/>',
        f'      <geom type="cylinder" size="0.13 0.02" pos="0 0 0.28" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.06 0.01 0.05" pos="0 -0.14 0.15" {_vis("0.85 0.15 0.10 1")}/>',
        "    </body>",
        '    <body name="sharps_b14" pos="-0.15 -4.55 0.40">',
        f'      <geom type="box" size="0.08 0.08 0.18" {_vis("0.85 0.15 0.12 1")}/>',
        f'      <geom type="box" size="0.06 0.06 0.01" pos="0 0 0.19" {_vis("0.95 0.95 0.90 1")}/>',
        "    </body>",
        '    <body name="tip_waste_b14" pos="0.15 -4.5 0.35">',
        f'      <geom type="cylinder" size="0.10 0.22" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.09 0.015" pos="0 0 0.22" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # --- Stir / hotplate + beaker ---
        '    <body name="stir_hotplate_b14" pos="2.4 -1.9 0.50">',
        f'      <geom type="box" size="0.12 0.12 0.05" {_vis("0.18 0.18 0.20 1")}/>',
        f'      <geom type="box" size="0.10 0.10 0.01" pos="0 0 0.05" {_vis("0.35 0.38 0.42 1")}/>',
        f'      <geom type="cylinder" size="0.045 0.06" pos="0 0 0.12" {_vis("0.75 0.88 0.95 0.40")}/>',
        f'      <geom type="cylinder" size="0.035 0.04" pos="0 0 0.10" {_vis("0.25 0.55 0.75 0.55")}/>',
        f'      <geom type="box" size="0.03 0.02 0.015" pos="0.08 -0.10 0.02" {_vis("0.95 0.35 0.20 1")}/>',
        "    </body>",
        # --- Open water bath ---
        '    <body name="water_bath_b14" pos="2.9 -1.85 0.48">',
        f'      <geom type="box" size="0.22 0.16 0.10" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="box" size="0.18 0.12 0.02" pos="0 0 0.08" {_vis("0.45 0.70 0.90 0.55")}/>',
        f'      <geom type="box" size="0.10 0.08 0.015" pos="0 0 0.12" {_vis("0.95 0.85 0.25 1")}/>',
    ]
    for i in range(6):
        lines.append(
            f'      <geom type="cylinder" size="0.008 0.03" pos="{-0.06 + (i % 3) * 0.06:.2f} '
            f'{-0.03 + (i // 3) * 0.06:.2f} 0.16" {_vis("0.70 0.85 0.95 0.50")}/>'
        )
    lines += [
        "    </body>",
        # --- LN2 dewar + cryogloves ---
        '    <body name="ln2_dewar_b14" pos="4.2 -2.8 0.55">',
        f'      <geom type="cylinder" size="0.16 0.35" {_vis("0.72 0.75 0.80 1")}/>',
        f'      <geom type="cylinder" size="0.14 0.04" pos="0 0 0.38" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.05 0.06" pos="0 0 0.46" {_vis("0.35 0.38 0.42 1")}/>',
        f'      <geom type="box" size="0.06 0.04 0.02" pos="0.22 0 0.10" {_vis("0.15 0.35 0.75 1")}/>',
        f'      <geom type="box" size="0.06 0.04 0.02" pos="0.22 0 0.15" {_vis("0.15 0.35 0.75 1")}/>',
        "    </body>",
        # --- Label printer + scanner ---
        '    <body name="label_printer_b14" pos="-3.8 -2.8 0.52">',
        f'      <geom type="box" size="0.12 0.10 0.08" {_vis("0.88 0.90 0.92 1")}/>',
        f'      <geom type="box" size="0.08 0.02 0.04" pos="0 -0.10 0.02" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="cylinder" size="0.03 0.04" pos="0.18 0 0.02" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.04 0.02 0.03" pos="0.18 -0.06 0.05" {_vis("0.25 0.45 0.85 1")}/>',
        "    </body>",
        # --- Balance clutter: weigh boats + spatula ---
        '    <body name="weigh_boats_b14" pos="1.3 3.35 0.52">',
        f'      <geom type="box" size="0.04 0.04 0.008" {_vis("0.95 0.95 0.92 1")}/>',
        f'      <geom type="box" size="0.04 0.04 0.008" pos="0.10 0 0" {_vis("0.95 0.95 0.92 1")}/>',
        f'      <geom type="capsule" size="0.005 0.06" pos="0.05 0.08 0.02" euler="0 1.0 0.5" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="cylinder" size="0.03 0.05" pos="-0.12 0.05 0.05" {_vis("0.85 0.90 0.95 0.45")}/>',
        "    </body>",
        # --- Parafilm + tape dispenser ---
        '    <body name="parafilm_b14" pos="-2.5 -3.0 0.50">',
        f'      <geom type="cylinder" size="0.04 0.05" {_vis("0.95 0.95 0.88 1")}/>',
        f'      <geom type="box" size="0.06 0.04 0.03" pos="0.12 0 0" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="cylinder" size="0.025 0.02" pos="0.12 0 0.04" {_vis("0.25 0.55 0.85 1")}/>',
        "    </body>",
        # --- Multichannel pipette + reservoir ---
        '    <body name="multichannel_b14" pos="-1.6 -3.0 0.52">',
        f'      <geom type="box" size="0.10 0.03 0.02" {_vis("0.15 0.45 0.85 1")}/>',
        f'      <geom type="box" size="0.02 0.02 0.06" pos="-0.08 0 0.04" {_vis("0.25 0.28 0.32 1")}/>',
    ]
    for i in range(8):
        lines.append(
            f'      <geom type="cylinder" size="0.004 0.04" pos="{-0.07 + i * 0.018:.3f} 0 -0.04" '
            f'{_vis("0.70 0.75 0.80 1")}/>'
        )
    lines += [
        f'      <geom type="box" size="0.08 0.05 0.015" pos="0.18 0 0" {_vis("0.85 0.86 0.88 1")}/>',
        f'      <geom type="box" size="0.07 0.04 0.01" pos="0.18 0 0.02" {_vis("0.55 0.75 0.90 0.45")}/>',
        "    </body>",
        # Hero camera for experiment bay
        '    <camera name="hero_experiment" pos="0.8 -4.8 1.4" xyaxes="1 0.2 0 -0.1 0.4 1"/>',
        '    <camera name="hero_pcr" pos="0.2 -2.6 1.1" xyaxes="1 0.4 0 -0.15 0.35 1"/>',
    ]
    return "\n".join(lines)


def _tc_experiment_xml() -> str:
    """Batch 15 — TC suite / cold / automation densify for experiment workflows."""
    lines = [
        '    <!-- ===== TC / cold / automation experiment densify (batch 15) ===== -->',
        # T75 / T25 flask stacks beside incubator
        '    <body name="t75_stack_b15" pos="0.85 6.55 0.55">',
    ]
    for i in range(6):
        lines.append(
            f'      <geom type="box" size="0.08 0.04 0.012" pos="0 0 {i * 0.028:.3f}" '
            f'{_vis("0.75 0.88 0.95 0.45")}/>'
        )
        lines.append(
            f'      <geom type="box" size="0.06 0.03 0.008" pos="0 0 {0.005 + i * 0.028:.3f}" '
            f'{_vis("0.90 0.45 0.45 0.55")}/>'
        )
    lines += [
        "    </body>",
        '    <body name="dish_tower_b15" pos="1.15 6.55 0.52">',
    ]
    for i in range(8):
        lines.append(
            f'      <geom type="cylinder" size="0.045 0.008" pos="0 0 {i * 0.018:.3f}" '
            f'{_vis("0.85 0.90 0.95 0.40")}/>'
        )
    lines += [
        "    </body>",
        '    <body name="multiwell_stack_b15" pos="1.45 6.5 0.52">',
    ]
    for i in range(5):
        lines.append(
            f'      <geom type="box" size="0.064 0.043 0.008" pos="0 0 {i * 0.02:.3f}" '
            f'{_vis("0.92 0.93 0.95 1")}/>'
        )
    lines += [
        "    </body>",
        # Passage reagent cart
        '    <body name="passage_cart_b15" pos="-0.6 5.8 0.50">',
        f'      <geom type="box" size="0.35 0.25 0.02" {_vis("0.12 0.12 0.14 1",1,1)}/>',
        f'      <geom type="box" size="0.33 0.23 0.28" pos="0 0 -0.30" {_vis("0.72 0.74 0.76 1",1,1)}/>',
        f'      <geom type="cylinder" size="0.035 0.03" pos="-0.25 -0.18 -0.58" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.035 0.03" pos="0.25 -0.18 -0.58" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.035 0.03" pos="-0.25 0.18 -0.58" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.035 0.03" pos="0.25 0.18 -0.58" {_vis("0.20 0.20 0.22 1")}/>',
        f'      <geom type="cylinder" size="0.035 0.08" pos="-0.20 0.05 0.09" {_vis("0.85 0.90 0.95 0.50")}/>',  # PBS
        f'      <geom type="cylinder" size="0.028 0.015" pos="-0.20 0.05 0.18" {_vis("0.25 0.45 0.75 1")}/>',
        f'      <geom type="cylinder" size="0.030 0.06" pos="-0.05 0.05 0.07" {_vis("0.90 0.55 0.25 0.65")}/>',  # trypsin
        f'      <geom type="cylinder" size="0.035 0.07" pos="0.12 0.05 0.08" {_vis("0.85 0.45 0.35 0.60")}/>',  # FBS
        f'      <geom type="cylinder" size="0.025 0.10" pos="0.22 -0.08 0.10" {_vis("0.92 0.93 0.95 1")}/>',  # pipet aid
        f'      <geom type="box" size="0.06 0.04 0.03" pos="-0.15 -0.12 0.04" {_vis("0.95 0.85 0.25 1")}/>',
        "    </body>",
        # CO2 cylinder bank
        '    <body name="co2_bank_b15" pos="0.5 6.9 0.55">',
        f'      <geom type="cylinder" size="0.09 0.55" {_vis("0.55 0.58 0.65 1")}/>',
        f'      <geom type="cylinder" size="0.09 0.55" pos="0.22 0 0" {_vis("0.55 0.58 0.65 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.06" pos="0 0 0.58" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.06" pos="0.22 0 0.58" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="box" size="0.08 0.03 0.04" pos="0.08 0.08 0.40" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="cylinder" size="0.015 0.12" pos="0.08 0.15 0.40" euler="1.2 0 0" {_vis("0.35 0.38 0.42 1")}/>',
        "    </body>",
        # Cryobox farm near ULT
        '    <body name="cryobox_farm_b15" pos="3.7 1.0 0.48">',
        f'      <geom type="box" size="0.28 0.20 0.02" {_vis("0.55 0.58 0.62 1")}/>',
    ]
    for i in range(12):
        cx = -0.18 + (i % 4) * 0.12
        cy = -0.10 + (i // 4) * 0.10
        color = ("0.95 0.85 0.25 1", "0.25 0.65 0.85 1", "0.85 0.45 0.55 1")[i % 3]
        lines.append(
            f'      <geom type="box" size="0.05 0.05 0.04" pos="{cx:.2f} {cy:.2f} 0.05" {_vis(color)}/>'
        )
    lines += [
        "    </body>",
        '    <body name="mr_frosty_b15" pos="3.9 0.55 0.52">',
        f'      <geom type="cylinder" size="0.06 0.08" {_vis("0.15 0.45 0.85 1")}/>',
        f'      <geom type="cylinder" size="0.055 0.015" pos="0 0 0.09" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="cylinder" size="0.06 0.08" pos="0.15 0 0" {_vis("0.15 0.45 0.85 1")}/>',
        f'      <geom type="cylinder" size="0.055 0.015" pos="0.15 0 0.09" {_vis("0.25 0.28 0.32 1")}/>',
        "    </body>",
        # Hamilton deck clutter
        '    <body name="hamilton_tips_b15" pos="-0.35 4.85 0.85">',
        f'      <geom type="box" size="0.08 0.06 0.03" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom type="box" size="0.08 0.06 0.03" pos="0.20 0 0" {_vis("0.25 0.65 0.85 1")}/>',
        f'      <geom type="box" size="0.08 0.06 0.03" pos="0.40 0 0" {_vis("0.85 0.45 0.55 1")}/>',
        f'      <geom type="box" size="0.10 0.07 0.02" pos="0.10 0.18 0" {_vis("0.85 0.86 0.88 1")}/>',
        f'      <geom type="box" size="0.09 0.06 0.015" pos="0.10 0.18 0.03" {_vis("0.55 0.75 0.90 0.45")}/>',
        f'      <geom type="box" size="0.064 0.043 0.012" pos="0.35 0.18 0.02" {_vis("0.20 0.35 0.55 1")}/>',
        "    </body>",
        # Hypoxia glovebox
        '    <body name="hypoxia_box_b15" pos="3.0 5.5 0.85">',
        f'      <geom type="box" size="0.55 0.40 0.45" {_vis("0.88 0.90 0.93 1")}/>',
        f'      <geom type="box" size="0.48 0.01 0.35" pos="0 -0.42 0" {_vis("0.55 0.75 0.90 0.35")}/>',
        f'      <geom type="cylinder" size="0.08 0.02" pos="-0.18 -0.42 -0.10" euler="1.57 0 0" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="cylinder" size="0.08 0.02" pos="0.18 -0.42 -0.10" euler="1.57 0 0" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.08 0.02 0.05" pos="0.35 -0.42 0.30" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <geom type="box" size="0.40 0.30 0.015" pos="0 0 -0.35" {_vis("0.72 0.74 0.76 1")}/>',
        f'      <geom type="box" size="0.04 0.025 0.012" pos="-0.15 0 -0.30" {_vis("0.90 0.40 0.40 0.5")}/>',
        f'      <light pos="0 0 0.35" dir="0 0 -1" diffuse="0.4 0.55 0.70" cutoff="40"/>',
        "    </body>",
        # Clinical swing centrifuge
        '    <body name="cell_spin_b15" pos="2.2 5.6 0.55">',
        f'      <geom type="box" size="0.22 0.20 0.18" {_vis("0.88 0.90 0.92 1")}/>',
        f'      <geom type="cylinder" size="0.14 0.04" pos="0 0 0.20" {_vis("0.25 0.35 0.55 1")}/>',
        f'      <geom type="box" size="0.08 0.01 0.04" pos="0 -0.22 0.05" {_vis("0.15 0.25 0.40 1")}/>',
        f'      <geom type="cylinder" size="0.015 0.06" pos="-0.08 0 0.26" {_vis("0.75 0.88 0.95 0.50")}/>',
        f'      <geom type="cylinder" size="0.015 0.06" pos="0.08 0 0.26" {_vis("0.75 0.88 0.95 0.50")}/>',
        "    </body>",
        # Mycoplasma kit station
        '    <body name="mycoplasma_b15" pos="1.9 5.85 0.52">',
        f'      <geom type="box" size="0.10 0.08 0.04" {_vis("0.95 0.95 0.92 1")}/>',
        f'      <geom type="box" size="0.06 0.04 0.02" pos="0.14 0 0" {_vis("0.15 0.55 0.35 1")}/>',
        f'      <geom type="box" size="0.05 0.035 0.015" pos="0.14 0.10 0" {_vis("0.85 0.25 0.20 1")}/>',
    ]
    for i in range(6):
        lines.append(
            f'      <geom type="cylinder" size="0.006 0.02" pos="{-0.06 + i * 0.024:.3f} -0.04 0.05" '
            f'{_vis("0.70 0.85 0.95 0.55")}/>'
        )
    lines += [
        "    </body>",
        # Extra media bottles on TC fridge top
        '    <body name="media_top_b15" pos="3.4 6.4 1.55">',
        f'      <geom type="cylinder" size="0.04 0.08" pos="-0.12 0 0" {_vis("0.90 0.40 0.45 0.55")}/>',
        f'      <geom type="cylinder" size="0.04 0.08" pos="0.05 0 0" {_vis("0.40 0.70 0.85 0.55")}/>',
        f'      <geom type="cylinder" size="0.035 0.06" pos="0.18 0.08 0" {_vis("0.85 0.90 0.70 0.55")}/>',
        "    </body>",
        # Dry ice bin
        '    <body name="dry_ice_b15" pos="5.2 -0.8 0.40">',
        f'      <geom type="box" size="0.25 0.22 0.30" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.22 0.19 0.05" pos="0 0 0.20" {_vis("0.92 0.95 0.98 0.85")}/>',
        f'      <geom type="box" size="0.20 0.02 0.08" pos="0 -0.24 0.10" {_vis("0.15 0.40 0.75 1")}/>',
        "    </body>",
        '    <camera name="hero_tc_work" pos="-1.5 4.6 1.6" xyaxes="0.3 1 0 -0.25 0.08 1"/>',
        '    <camera name="hero_cold" pos="2.8 -0.5 1.5" xyaxes="1 0.3 0 -0.15 0.4 1"/>',
    ]
    return "\n".join(lines)


def _ngs_chem_xml() -> str:
    """Batch 16 — NGS library prep + chemistry hood densify."""
    lines = [
        '    <!-- ===== NGS / chemistry experiment densify (batch 16) ===== -->',
        # Library prep bench near NovaSeq / MiSeq
        '    <body name="libprep_b16" pos="3.6 5.2 0.50">',
        f'      <geom type="box" size="0.55 0.30 0.02" {_vis("0.12 0.12 0.14 1")}/>',
        f'      <geom type="box" size="0.52 0.28 0.28" pos="0 0 -0.30" {_vis("0.72 0.74 0.76 1")}/>',
        # magnetic rack
        f'      <geom type="box" size="0.10 0.04 0.04" pos="-0.35 0.05 0.05" {_vis("0.25 0.28 0.32 1")}/>',
    ]
    for i in range(8):
        lines.append(
            f'      <geom type="cylinder" size="0.006 0.025" pos="{-0.42 + i * 0.02:.3f} 0.05 0.09" '
            f'{_vis("0.70 0.85 0.95 0.55")}/>'
        )
    lines += [
        # AMPure bottle
        f'      <geom type="cylinder" size="0.03 0.06" pos="-0.15 0.10 0.07" {_vis("0.55 0.25 0.75 0.70")}/>',
        f'      <geom type="cylinder" size="0.025 0.015" pos="-0.15 0.10 0.14" {_vis("0.25 0.25 0.28 1")}/>',
        # index plate
        f'      <geom type="box" size="0.064 0.043 0.008" pos="0.05 0.08 0.03" {_vis("0.15 0.40 0.80 1")}/>',
        # 96-well PCR plate
        f'      <geom type="box" size="0.064 0.043 0.008" pos="0.22 0.08 0.03" {_vis("0.92 0.93 0.95 1")}/>',
        f'      <geom type="box" size="0.060 0.040 0.002" pos="0.22 0.08 0.05" {_vis("0.75 0.88 0.95 0.40")}/>',
        # tip boxes
        f'      <geom type="box" size="0.055 0.04 0.03" pos="-0.30 -0.12 0.04" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom type="box" size="0.055 0.04 0.03" pos="-0.15 -0.12 0.04" {_vis("0.25 0.65 0.85 1")}/>',
        f'      <geom type="box" size="0.08 0.05 0.02" pos="0.15 -0.12 0.03" {_vis("0.85 0.86 0.88 1")}/>',
        "    </body>",
        # MiSeq cartridge + PR2
        '    <body name="miseq_cart_b16" pos="4.5 5.5 0.52">',
        f'      <geom type="box" size="0.10 0.08 0.12" {_vis("0.15 0.45 0.85 1")}/>',
        f'      <geom type="box" size="0.08 0.06 0.02" pos="0 0 0.14" {_vis("0.85 0.86 0.88 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.10" pos="0.18 0 0.05" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'      <geom type="box" size="0.06 0.04 0.008" pos="-0.16 0 0.02" {_vis("0.55 0.75 0.90 0.50")}/>',
        "    </body>",
        # qPCR plate setup near QS5
        '    <body name="qpcr_setup_b16" pos="5.2 -0.8 0.50">',
        f'      <geom type="box" size="0.064 0.043 0.01" {_vis("0.92 0.93 0.95 1")}/>',
        f'      <geom type="box" size="0.070 0.050 0.002" pos="0 0 0.02" {_vis("0.75 0.88 0.95 0.35")}/>',
        f'      <geom type="box" size="0.05 0.035 0.02" pos="0.14 0 0.02" {_vis("0.15 0.45 0.85 1")}/>',
        f'      <geom type="box" size="0.04 0.03 0.015" pos="0.14 0.10 0.02" {_vis("0.95 0.55 0.20 1")}/>',
    ]
    for i in range(8):
        lines.append(
            f'      <geom type="cylinder" size="0.005 0.018" pos="{-0.04 + (i % 4) * 0.025:.3f} '
            f'{-0.015 + (i // 4) * 0.03:.3f} 0.04" {_vis("0.70 0.85 0.95 0.55")}/>'
        )
    lines += [
        "    </body>",
        # Fume hood chemistry densify (inside existing hood footprint)
        '    <body name="hood_chem_b16" pos="3.2 -2.15 0.55">',
        f'      <geom type="cylinder" size="0.04 0.06" {_vis("0.75 0.88 0.95 0.40")}/>',  # RB flask
        f'      <geom type="cylinder" size="0.025 0.04" pos="0 0 0.10" {_vis("0.85 0.90 0.95 0.40")}/>',
        f'      <geom type="cylinder" size="0.03 0.08" pos="0 0 0.20" {_vis("0.75 0.88 0.95 0.35")}/>',  # condenser
        f'      <geom type="box" size="0.10 0.10 0.04" pos="0.20 0 0" {_vis("0.18 0.18 0.20 1")}/>',  # stir
        f'      <geom type="cylinder" size="0.035 0.05" pos="0.20 0 0.08" {_vis("0.55 0.75 0.90 0.45")}/>',
        f'      <geom type="cylinder" size="0.04 0.07" pos="-0.20 0.05 0.05" {_vis("0.55 0.55 0.58 0.70")}/>',  # waste
        f'      <geom type="cylinder" size="0.03 0.06" pos="-0.35 0 0.04" {_vis("0.55 0.28 0.08 0.80")}/>',
        f'      <geom type="box" size="0.05 0.04 0.03" pos="0.35 0.08 0.02" {_vis("0.95 0.85 0.25 1")}/>',
        "    </body>",
        # Wash bottles
        '    <body name="wash_bottles_b16" pos="2.6 -2.2 0.55">',
        f'      <geom type="cylinder" size="0.035 0.08" {_vis("0.85 0.90 0.95 0.45")}/>',
        f'      <geom type="capsule" size="0.01 0.05" pos="0.02 0 0.12" euler="0 0.8 0" {_vis("0.70 0.72 0.75 1")}/>',
        f'      <geom type="cylinder" size="0.035 0.08" pos="0.12 0 0" {_vis("0.55 0.75 0.90 0.50")}/>',
        f'      <geom type="capsule" size="0.01 0.05" pos="0.14 0 0.12" euler="0 0.8 0" {_vis("0.70 0.72 0.75 1")}/>',
        f'      <geom type="cylinder" size="0.035 0.08" pos="0.24 0 0" {_vis("0.75 0.88 0.95 0.40")}/>',
        f'      <geom type="capsule" size="0.01 0.05" pos="0.26 0 0.12" euler="0 0.8 0" {_vis("0.70 0.72 0.75 1")}/>',
        "    </body>",
        # Enzyme freezer box rack
        '    <body name="enzyme_rack_b16" pos="4.0 -1.3 0.50">',
        f'      <geom type="box" size="0.16 0.12 0.02" {_vis("0.55 0.72 0.88 0.55")}/>',
        f'      <geom type="box" size="0.06 0.05 0.04" pos="-0.08 0 0.05" {_vis("0.25 0.55 0.85 1")}/>',
        f'      <geom type="box" size="0.06 0.05 0.04" pos="0.02 0 0.05" {_vis("0.85 0.45 0.25 1")}/>',
        f'      <geom type="box" size="0.06 0.05 0.04" pos="0.10 0.06 0.05" {_vis("0.25 0.70 0.45 1")}/>',
        f'      <geom type="box" size="0.08 0.06 0.03" pos="0 -0.08 0.04" {_vis("0.15 0.15 0.18 1")}/>',
        "    </body>",
        # TapeStation ScreenTape cassettes
        '    <body name="screentape_b16" pos="3.2 -0.3 0.50">',
        f'      <geom type="box" size="0.08 0.05 0.008" {_vis("0.92 0.93 0.95 1")}/>',
        f'      <geom type="box" size="0.08 0.05 0.008" pos="0 0 0.02" {_vis("0.85 0.90 0.95 1")}/>',
        f'      <geom type="box" size="0.05 0.035 0.03" pos="0.14 0 0.02" {_vis("0.15 0.40 0.70 1")}/>',
        "    </body>",
        # Fragment Analyzer capillary cassette stub
        '    <body name="fa_cassette_b16" pos="2.8 0.0 0.52">',
        f'      <geom type="box" size="0.12 0.08 0.06" {_vis("0.25 0.45 0.75 1")}/>',
        f'      <geom type="box" size="0.10 0.06 0.01" pos="0 0 0.07" {_vis("0.85 0.86 0.88 1")}/>',
        "    </body>",
        '    <camera name="hero_ngs" pos="4.8 4.2 1.5" xyaxes="0.5 0.85 0 -0.25 0.15 1"/>',
        '    <camera name="hero_hood" pos="4.5 -3.2 1.4" xyaxes="0.7 0.7 0 -0.25 0.25 1"/>',
    ]
    return "\n".join(lines)


def _logistics_xml() -> str:
    """Batch 17 — plate hotels, sample drop-off, bench robot densify."""
    lines = [
        '    <!-- ===== Sample logistics / plate hotels (batch 17) ===== -->',
        '    <body name="plate_hotel_amb_b17" pos="1.0 4.2 0.95">',
        f'      <geom type="box" size="0.22 0.20 0.85" {_vis("0.85 0.86 0.88 1")}/>',
        f'      <geom type="box" size="0.18 0.01 0.75" pos="0 -0.21 0" {_vis("0.55 0.75 0.90 0.30")}/>',
    ]
    for i in range(10):
        occupied = i % 3 != 0
        z = -0.65 + i * 0.14
        lines.append(
            f'      <geom type="box" size="0.16 0.14 0.008" pos="0 0 {z:.2f}" {_vis("0.55 0.58 0.62 1")}/>'
        )
        if occupied:
            lines.append(
                f'      <geom type="box" size="0.064 0.043 0.006" pos="0 -0.05 {z + 0.02:.2f}" '
                f'{_vis("0.20 0.55 0.35 1")}/>'
            )
    lines += [
        "    </body>",
        '    <body name="plate_hotel_37_b17" pos="1.6 4.2 0.95">',
        f'      <geom type="box" size="0.22 0.20 0.85" {_vis("0.88 0.90 0.93 1")}/>',
        f'      <geom type="box" size="0.18 0.01 0.75" pos="0 -0.21 0" {_vis("0.70 0.85 0.95 0.35")}/>',
        f'      <geom type="box" size="0.06 0.02 0.04" pos="0.10 -0.22 0.70" {_vis("0.15 0.40 0.70 1")}/>',
        f'      <light pos="0 0 0.7" dir="0 0 -1" diffuse="0.35 0.30 0.25" cutoff="35"/>',
    ]
    for i in range(8):
        z = -0.55 + i * 0.15
        lines.append(
            f'      <geom type="box" size="0.064 0.043 0.006" pos="0 -0.05 {z:.2f}" '
            f'{_vis("0.95 0.85 0.25 1")}/>'
        )
    lines += [
        "    </body>",
        '    <body name="dropoff_rack_b17" pos="5.5 4.6 0.55">',
        f'      <geom type="box" size="0.18 0.12 0.03" {_vis("0.95 0.85 0.25 1")}/>',
    ]
    for i in range(16):
        tx = -0.12 + (i % 8) * 0.034
        ty = -0.05 + (i // 8) * 0.08
        lines.append(
            f'      <geom type="cylinder" size="0.01 0.04" pos="{tx:.3f} {ty:.3f} 0.06" '
            f'{_vis("0.70 0.85 0.95 0.55")}/>'
        )
    lines += [
        f'      <geom type="box" size="0.10 0.08 0.08" pos="0.28 0 0.05" {_vis("0.25 0.55 0.85 0.85")}/>',
        "    </body>",
        '    <body name="tip_pallet_b17" pos="0.4 4.5 0.48">',
        f'      <geom type="box" size="0.22 0.18 0.02" {_vis("0.55 0.58 0.62 1")}/>',
    ]
    for i in range(6):
        lines.append(
            f'      <geom type="box" size="0.055 0.04 0.03" '
            f'pos="{-0.12 + (i % 3) * 0.12:.2f} {-0.06 + (i // 3) * 0.10:.2f} 0.04" '
            f'{_vis(("0.95 0.85 0.25 1", "0.25 0.65 0.85 1", "0.85 0.45 0.55 1")[i % 3])}/>'
        )
    lines += [
        f'      <geom type="cylinder" size="0.08 0.12" pos="0.35 0 0.10" {_vis("0.45 0.48 0.52 1")}/>',
        f'      <geom type="cylinder" size="0.07 0.02" pos="0.35 0 0.22" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # Bench robot over small plate deck
        '    <body name="bench_robot_b17" pos="0.2 3.9 0.70">',
        f'      <geom type="box" size="0.35 0.25 0.02" {_vis("0.18 0.18 0.20 1")}/>',
        f'      <geom type="cylinder" size="0.04 0.08" pos="-0.20 0 0.08" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="capsule" size="0.025 0.12" pos="-0.10 0 0.22" euler="0 1.0 0" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="capsule" size="0.02 0.10" pos="0.08 0 0.28" euler="0 0.6 0" {_vis("0.75 0.78 0.82 1")}/>',
        f'      <geom type="box" size="0.03 0.02 0.04" pos="0.18 0 0.22" {_vis("0.25 0.28 0.32 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.006" pos="0.10 0.08 0.03" {_vis("0.20 0.55 0.35 1")}/>',
        f'      <geom type="box" size="0.064 0.043 0.006" pos="0.10 -0.08 0.03" {_vis("0.95 0.85 0.25 1")}/>',
        f'      <geom type="box" size="0.055 0.04 0.03" pos="-0.05 0.10 0.04" {_vis("0.25 0.65 0.85 1")}/>',
        "    </body>",
        '    <camera name="hero_logistics" pos="2.2 2.8 1.8" xyaxes="0.6 0.8 0 -0.3 0.2 1"/>',
    ]
    return "\n".join(lines)


def _physics_cabling_xml() -> str:
    """Batch 18 — freejoint consumables (物理) + cable looms (配線 start)."""
    lines = [
        '    <!-- ===== Physics consumables + cabling (batch 18) ===== -->',
        # Island freejoint SBS plate (top ≈ z 0.47)
        '    <body name="phys_plate_b18" pos="0.55 -0.15 0.485">',
        '      <freejoint name="phys_plate_b18_free"/>',
        f'      <geom type="box" size="0.064 0.043 0.007" {_phys("0.20 0.55 0.35 1", 0.09)}/>',
        '      <site name="phys_plate_b18_grasp" pos="0 0 0.01" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        '    <body name="phys_plate_b18_b" pos="0.70 -0.15 0.485">',
        '      <freejoint name="phys_plate_b18_b_free"/>',
        f'      <geom type="box" size="0.064 0.043 0.007" {_phys("0.95 0.85 0.25 1", 0.09)}/>',
        '      <site name="phys_plate_b18_b_grasp" pos="0 0 0.01" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        # Tip boxes
        '    <body name="phys_tip_yellow_b18" pos="-0.25 0.22 0.505">',
        '      <freejoint name="phys_tip_yellow_b18_free"/>',
        f'      <geom type="box" size="0.055 0.040 0.030" {_phys("0.95 0.85 0.25 1", 0.12)}/>',
        '      <site name="phys_tip_yellow_b18_grasp" pos="0 0 0.03" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        '    <body name="phys_tip_blue_b18" pos="-0.10 0.22 0.505">',
        '      <freejoint name="phys_tip_blue_b18_free"/>',
        f'      <geom type="box" size="0.055 0.040 0.030" {_phys("0.25 0.65 0.85 1", 0.12)}/>',
        "    </body>",
        # Kimwipe + EtOH
        '    <body name="phys_kimwipe_b18" pos="0.25 -0.25 0.52">',
        '      <freejoint name="phys_kimwipe_b18_free"/>',
        f'      <geom type="box" size="0.045 0.035 0.040" {_phys("0.15 0.35 0.75 1", 0.18)}/>',
        f'      <geom type="box" size="0.030 0.006 0.018" pos="0 -0.032 0.01" {_vis("0.96 0.96 0.97 1")}/>',
        '      <site name="phys_kimwipe_b18_grasp" pos="0 0 0.04" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        '    <body name="phys_etoh_b18" pos="0.40 -0.25 0.55">',
        '      <freejoint name="phys_etoh_b18_free"/>',
        f'      <geom type="cylinder" size="0.025 0.070" {_phys("0.85 0.90 0.95 0.55", 0.22)}/>',
        f'      <geom type="cylinder" size="0.012 0.025" pos="0 0 0.09" {_vis("0.25 0.25 0.28 1")}/>',
        '      <site name="phys_etoh_b18_grasp" pos="0 0 0.08" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        # Tube rack (empty shell as collider; tubes decorative)
        '    <body name="phys_rack_b18" pos="-0.55 -0.20 0.50">',
        '      <freejoint name="phys_rack_b18_free"/>',
        f'      <geom type="box" size="0.10 0.07 0.020" {_phys("0.95 0.85 0.25 1", 0.14)}/>',
    ]
    for i in range(12):
        tx = -0.07 + (i % 6) * 0.028
        ty = -0.03 + (i // 6) * 0.05
        lines.append(
            f'      <geom type="cylinder" size="0.007 0.030" pos="{tx:.3f} {ty:.3f} 0.045" '
            f'{_vis("0.70 0.85 0.95 0.50")}/>'
        )
    lines += [
        '      <site name="phys_rack_b18_grasp" pos="0 0 0.05" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        # Ice pan
        '    <body name="phys_ice_b18" pos="0.15 0.25 0.515">',
        '      <freejoint name="phys_ice_b18_free"/>',
        f'      <geom type="box" size="0.09 0.07 0.035" {_phys("0.55 0.72 0.88 0.70", 0.40)}/>',
        f'      <geom type="box" size="0.08 0.06 0.01" pos="0 0 0.03" {_vis("0.92 0.95 0.98 0.80")}/>',
        '      <site name="phys_ice_b18_grasp" pos="0 0 0.04" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        # Loose P200 pipette
        '    <body name="phys_pipette_b18" pos="-0.40 0.10 0.58">',
        '      <freejoint name="phys_pipette_b18_free"/>',
        f'      <geom type="cylinder" size="0.008 0.10" {_phys("0.85 0.25 0.20 1", 0.07)}/>',
        f'      <geom type="cylinder" size="0.012 0.02" pos="0 0 0.10" {_vis("0.25 0.28 0.32 1")}/>',
        '      <site name="phys_pipette_b18_grasp" pos="0 0 0.05" size="0.006" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        # Cryobox on cold alley (near freezer farm)
        '    <body name="phys_cryobox_b18" pos="3.9 0.85 0.53">',
        '      <freejoint name="phys_cryobox_b18_free"/>',
        f'      <geom type="box" size="0.055 0.055 0.045" {_phys("0.95 0.85 0.25 1", 0.20)}/>',
        '      <site name="phys_cryobox_b18_grasp" pos="0 0 0.05" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        # Parafilm roll on black bench
        '    <body name="phys_parafilm_b18" pos="1.1 -2.15 0.52">',
        '      <freejoint name="phys_parafilm_b18_free"/>',
        f'      <geom type="cylinder" size="0.03 0.035" euler="0 1.5708 0" {_phys("0.95 0.95 0.88 1", 0.15)}/>',
        "    </body>",
        # Glove box on black bench
        '    <body name="phys_gloves_b18" pos="1.4 -2.15 0.54">',
        '      <freejoint name="phys_gloves_b18_free"/>',
        f'      <geom type="box" size="0.08 0.04 0.055" {_phys("0.35 0.55 0.85 1", 0.30)}/>',
        '      <site name="phys_gloves_b18_grasp" pos="0 0 0.05" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        # --- Cable looms (visual only, contype=0) ---
        # thermocycler @ 0.2 3.5 0.50 → floor outlet
        '    <body name="cable_thermocycler_b18" pos="0.2 3.5 0.15">',
        f'      <geom type="capsule" size="0.008 0.12" pos="0 -0.15 0" euler="1.2 0 0" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="capsule" size="0.008 0.10" pos="0 -0.35 -0.05" euler="0.4 0 0" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.03 0.02 0.015" pos="0 -0.48 -0.08" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # gel_doc @ -2.8 -4.3
        '    <body name="cable_gel_doc_b18" pos="-2.8 -4.3 0.20">',
        f'      <geom type="capsule" size="0.008 0.15" pos="0.15 0 0" euler="0 0 1.0" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="capsule" size="0.008 0.12" pos="0.40 0.05 -0.05" euler="0.5 0 0.8" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.03 0.02 0.015" pos="0.55 0.10 -0.10" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # incubator_co2_b @ 0.3 6.5 — CO2 + power
        '    <body name="cable_incubator_b18" pos="0.3 6.5 0.20">',
        f'      <geom type="capsule" size="0.010 0.18" pos="-0.25 0 0.15" euler="0 1.2 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="capsule" size="0.008 0.12" pos="0.25 0.15 0" euler="0.8 0 0.5" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.03 0.02 0.015" pos="0.40 0.28 -0.05" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # refrig centrifuge @ -4.5 -4.2
        '    <body name="cable_cent_b18" pos="-4.5 -4.2 0.15">',
        f'      <geom type="capsule" size="0.008 0.14" pos="0.20 0 0" euler="0 0 0.9" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="capsule" size="0.008 0.10" pos="0.42 0.08 -0.04" euler="0.5 0 0.6" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.03 0.02 0.015" pos="0.55 0.15 -0.08" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # Hamilton power + data
        '    <body name="cable_hamilton_b18" pos="-0.2 4.8 0.25">',
        f'      <geom type="capsule" size="0.010 0.20" pos="0.50 0.10 0" euler="0 0 0.4" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="capsule" size="0.006 0.15" pos="0.55 -0.15 0.05" euler="0.3 0 -0.5" {_vis("0.25 0.45 0.75 1")}/>',
        f'      <geom type="box" size="0.04 0.03 0.02" pos="0.75 0.20 -0.05" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # BSC power + vacuum line
        '    <body name="cable_bsc_b18" pos="-3.8 6.4 0.30">',
        f'      <geom type="capsule" size="0.008 0.16" pos="0.60 0 0.20" euler="0 1.0 0" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="capsule" size="0.012 0.20" pos="0.90 0 -0.10" euler="0.3 0.8 0" {_vis("0.55 0.58 0.62 1")}/>',
        f'      <geom type="box" size="0.03 0.02 0.015" pos="0.85 0.15 0.35" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # ULT monitor cable
        '    <body name="cable_ult_b18" pos="4.5 1.0 0.40">',
        f'      <geom type="capsule" size="0.006 0.18" pos="-0.35 -0.20 0.30" euler="0.5 0.8 0" {_vis("0.25 0.45 0.75 1")}/>',
        f'      <geom type="capsule" size="0.008 0.12" pos="-0.55 -0.35 0.10" euler="0.8 0 0.3" {_vis("0.15 0.15 0.18 1")}/>',
        "    </body>",
        '    <camera name="hero_physics" pos="0.9 -1.1 1.15" xyaxes="0.9 0.4 0 -0.15 0.35 1"/>',
    ]
    return "\n".join(lines)


def _physics_expand_xml() -> str:
    """Batch 19 — more freejoint consumables + imaging/seq cable looms."""
    lines = [
        '    <!-- ===== Physics expand + more cabling (batch 19) ===== -->',
        # TC media bottles on passage cart area
        '    <body name="phys_media_b19" pos="-0.75 5.85 0.60">',
        '      <freejoint name="phys_media_b19_free"/>',
        f'      <geom type="cylinder" size="0.035 0.08" {_phys("0.90 0.40 0.45 0.60", 0.28)}/>',
        f'      <geom type="cylinder" size="0.028 0.015" pos="0 0 0.10" {_vis("0.85 0.86 0.88 1")}/>',
        '      <site name="phys_media_b19_grasp" pos="0 0 0.09" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        '    <body name="phys_pbs_b19" pos="-0.55 5.85 0.60">',
        '      <freejoint name="phys_pbs_b19_free"/>',
        f'      <geom type="cylinder" size="0.035 0.08" {_phys("0.85 0.90 0.95 0.50", 0.28)}/>',
        f'      <geom type="cylinder" size="0.028 0.015" pos="0 0 0.10" {_vis("0.25 0.45 0.75 1")}/>',
        '      <site name="phys_pbs_b19_grasp" pos="0 0 0.09" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        '    <body name="phys_trypsin_b19" pos="-0.35 5.85 0.58">',
        '      <freejoint name="phys_trypsin_b19_free"/>',
        f'      <geom type="cylinder" size="0.028 0.06" {_phys("0.90 0.55 0.25 0.70", 0.15)}/>',
        f'      <geom type="cylinder" size="0.022 0.012" pos="0 0 0.08" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        # Falcon rack near refrig centrifuge
        '    <body name="phys_falcon_b19" pos="-3.9 -4.0 0.52">',
        '      <freejoint name="phys_falcon_b19_free"/>',
        f'      <geom type="box" size="0.12 0.08 0.025" {_phys("0.95 0.85 0.25 1", 0.16)}/>',
    ]
    for i in range(6):
        x = -0.08 + (i % 3) * 0.08
        y = -0.03 + (i // 3) * 0.06
        lines.append(
            f'      <geom type="cylinder" size="0.014 0.07" pos="{x:.2f} {y:.2f} 0.08" '
            f'{_vis("0.75 0.88 0.95 0.45")}/>'
        )
    lines += [
        '      <site name="phys_falcon_b19_grasp" pos="0 0 0.05" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        # Multichannel + reservoir on molbio bench
        '    <body name="phys_mchannel_b19" pos="-1.5 -3.05 0.58">',
        '      <freejoint name="phys_mchannel_b19_free"/>',
        f'      <geom type="box" size="0.10 0.03 0.02" {_phys("0.15 0.45 0.85 1", 0.12)}/>',
        f'      <geom type="box" size="0.02 0.02 0.05" pos="-0.08 0 0.04" {_vis("0.25 0.28 0.32 1")}/>',
    ]
    for i in range(8):
        lines.append(
            f'      <geom type="cylinder" size="0.004 0.035" pos="{-0.07 + i * 0.018:.3f} 0 -0.04" '
            f'{_vis("0.70 0.75 0.80 1")}/>'
        )
    lines += [
        '      <site name="phys_mchannel_b19_grasp" pos="0 0 0.04" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        '    <body name="phys_reservoir_b19" pos="-1.25 -3.05 0.505">',
        '      <freejoint name="phys_reservoir_b19_free"/>',
        f'      <geom type="box" size="0.08 0.05 0.015" {_phys("0.85 0.86 0.88 1", 0.08)}/>',
        f'      <geom type="box" size="0.07 0.04 0.01" pos="0 0 0.02" {_vis("0.55 0.75 0.90 0.45")}/>',
        "    </body>",
        # Gel cassette
        '    <body name="phys_gel_b19" pos="-0.95 -3.7 0.51">',
        '      <freejoint name="phys_gel_b19_free"/>',
        f'      <geom type="box" size="0.04 0.008 0.055" {_phys("0.75 0.88 0.95 0.55", 0.05)}/>',
        f'      <geom type="box" size="0.035 0.004 0.048" pos="0 0.008 0" {_vis("0.20 0.55 0.35 0.60")}/>',
        '      <site name="phys_gel_b19_grasp" pos="0 0 0.05" size="0.006" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        # Tip box near PCR setup
        '    <body name="phys_tip_pcr_b19" pos="0.55 -3.40 0.505">',
        '      <freejoint name="phys_tip_pcr_b19_free"/>',
        f'      <geom type="box" size="0.055 0.040 0.030" {_phys("0.85 0.45 0.55 1", 0.12)}/>',
        "    </body>",
        # Serological pipette aid near TC
        '    <body name="phys_pipet_aid_b19" pos="-0.20 5.85 0.62">',
        '      <freejoint name="phys_pipet_aid_b19_free"/>',
        f'      <geom type="cylinder" size="0.025 0.10" {_phys("0.92 0.93 0.95 1", 0.20)}/>',
        f'      <geom type="cylinder" size="0.012 0.06" pos="0 0 -0.12" {_vis("0.75 0.88 0.95 0.50")}/>',
        '      <site name="phys_pipet_aid_b19_grasp" pos="0 0 0.05" size="0.008" rgba="1 0.2 0.2 0.8"/>',
        "    </body>",
        # Dish stack physics
        '    <body name="phys_dish_b19" pos="1.25 6.55 0.54">',
        '      <freejoint name="phys_dish_b19_free"/>',
        f'      <geom type="cylinder" size="0.045 0.012" {_phys("0.85 0.90 0.95 0.50", 0.06)}/>',
        "    </body>",
        # --- Imaging / seq cable looms ---
        '    <body name="cable_confocal_b19" pos="5.5 4.5 0.25">',
        f'      <geom type="capsule" size="0.010 0.22" pos="-0.40 -0.20 0.10" euler="0.4 0.9 0" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="capsule" size="0.006 0.15" pos="-0.55 -0.35 0.25" euler="0.6 0.5 0" {_vis("0.25 0.45 0.75 1")}/>',
        f'      <geom type="box" size="0.04 0.03 0.02" pos="-0.70 -0.45 0" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        '    <body name="cable_miseq_b19" pos="4.3 5.8 0.20">',
        f'      <geom type="capsule" size="0.008 0.16" pos="0.25 -0.20 0" euler="0.5 0 0.8" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="capsule" size="0.006 0.12" pos="0.40 -0.35 0.08" euler="0.3 0.5 0" {_vis("0.25 0.45 0.75 1")}/>',
        f'      <geom type="box" size="0.03 0.02 0.015" pos="0.50 -0.48 -0.05" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        '    <body name="cable_novaseq_b19" pos="3.0 5.8 0.25">',
        f'      <geom type="capsule" size="0.010 0.20" pos="0.40 -0.15 0.10" euler="0.3 0.7 0" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="capsule" size="0.008 0.14" pos="0.65 -0.30 0" euler="0.6 0 0.4" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.04 0.03 0.02" pos="0.80 -0.42 -0.05" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        '    <body name="cable_qpcr_b19" pos="1.5 2.6 0.15">',
        f'      <geom type="capsule" size="0.008 0.12" pos="0.20 -0.15 0" euler="0.7 0 0.5" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.03 0.02 0.015" pos="0.35 -0.30 -0.05" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        '    <body name="cable_balance_b19" pos="1.1 3.5 0.15">',
        f'      <geom type="capsule" size="0.006 0.10" pos="0.15 -0.12 0" euler="0.6 0 0.4" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="box" size="0.025 0.018 0.012" pos="0.28 -0.25 -0.04" {_vis("0.25 0.25 0.28 1")}/>',
        "    </body>",
        '    <body name="cable_nanodrop_b19" pos="2.5 3.4 0.15">',
        f'      <geom type="capsule" size="0.006 0.10" pos="0.12 -0.12 0" euler="0.5 0 0.5" {_vis("0.15 0.15 0.18 1")}/>',
        f'      <geom type="capsule" size="0.005 0.08" pos="0.22 -0.22 0.05" euler="0.3 0.4 0" {_vis("0.25 0.45 0.75 1")}/>',
        "    </body>",
        '    <camera name="hero_phys_tc" pos="-1.0 5.0 1.3" xyaxes="0.4 0.9 0 -0.25 0.1 1"/>',
    ]
    return "\n".join(lines)


def _core_overnight_xml() -> str:
    """Procedural in-core densify (物理/配線/装飾) — recommended overnight path."""
    if not SHOW_CORE_OVERNIGHT:
        return "    <!-- core overnight omitted (SHOW_CORE_OVERNIGHT=False) -->"
    from biospatial_os.sim_mujoco.wetlab_core_overnight import expansion_xml
    return expansion_xml()


def _overnight_xml() -> str:
    """Procedural spiral modules — optional; sprawl hidden in luxury showcase mode."""
    if not SHOW_OVERNIGHT_SPRAWL:
        return "    <!-- overnight sprawl omitted (SHOW_OVERNIGHT_SPRAWL=False) -->"
    from biospatial_os.sim_mujoco.wetlab_overnight import expansion_xml
    return expansion_xml()


def build_reference_xml() -> str:
    """Full standalone MJCF string for Studio / MjModel.from_xml_path."""
    return f"""<mujoco model="biospatial_reference_wetlab">
  <compiler angle="radian" inertiafromgeom="true"/>
  <option timestep="0.002" gravity="0 0 -9.81" integrator="implicitfast"/>
  <!-- Large arena: overnight spiral can exceed 2k bodies / 10k geoms -->
  <size memory="1G"/>
  <statistic center="0 0.5 1" extent="9"/>

  <visual>
    <headlight diffuse="0.65 0.65 0.65" ambient="0.35 0.35 0.35" specular="0 0 0"/>
    <rgba haze="0.15 0.18 0.22 1"/>
    <global azimuth="140" elevation="-20" offwidth="1600" offheight="900"/>
  </visual>

  <default>
    <geom friction="1 0.1 0.01" rgba="0.8 0.8 0.8 1"/>
  </default>

  <asset>
    <texture type="skybox" builtin="gradient" rgb1="0.62 0.70 0.78" rgb2="0.18 0.20 0.24"
             width="512" height="1024"/>
    <texture name="texepoxy" type="2d" builtin="flat" rgb1="0.74 0.76 0.78" rgb2="0.70 0.72 0.74"
             width="512" height="512" mark="cross" markrgb="0.71 0.73 0.75"/>
    <material name="epoxyfloor" texture="texepoxy" texuniform="true" texrepeat="6 6"
              reflectance="0.28" specular="0.45" shininess="0.55"/>
    <material name="woodfloor" texture="texepoxy" texuniform="true" texrepeat="6 6"
              reflectance="0.18"/>
  </asset>

  <worldbody>
{_room_shell_xml()}
{_island_xml()}
{_workstations_xml()}
{_teaching_bay_xml()}
{_culture_bay_xml()}
{_equipment_bay_xml()}
{_cold_storage_xml()}
{_safety_doors_xml()}
{_dense_instruments_xml()}
{_tissue_culture_suite_xml()}
{_molbio_corridor_xml()}
{_imaging_suite_xml()}
{_freezer_farm_xml()}
{_support_services_xml()}
{_genomics_climate_xml()}
{_gowning_automation_xml()}
{_histology_radio_xml()}
{_plant_qc_xml()}
{_auto_qc_bay_xml()}
{_analytics_bay_xml()}
{_luxury_core_xml()}
{_experiment_bay_xml()}
{_tc_experiment_xml()}
{_ngs_chem_xml()}
{_logistics_xml()}
{_physics_cabling_xml()}
{_physics_expand_xml()}
{_core_overnight_xml()}
{_overnight_xml()}
  </worldbody>
</mujoco>
"""


def arm_dressing_fragment() -> str:
    """Photo-gap props for the Franka arm cell (fixed; no freejoints).

    Skips items already present in ``lab_arm._scene_xml`` (Kimwipes, single
    pipettes, EtOH, reagent shelf, tip boxes). Places instruments at the deck
    rim so SBS pick sites stay clear.
    """
    tips = "\n".join(
        f'      <geom type="cylinder" size="0.0028 0.03" pos="{(-0.028 + i * 0.008):.3f} 0 -0.10" '
        f'{_vis("0.85 0.88 0.90 0.55")}/>'
        for i in range(8)
    )
    tubes = "\n".join(
        f'      <geom type="cylinder" size="0.005 0.035" pos="{(-0.04 + (i % 4) * 0.025):.3f} '
        f'{( -0.015 + (i // 4) * 0.03):.3f} 0.05" {_vis("0.75 0.88 0.95 0.45")}/>'
        for i in range(8)
    )
    return f"""
    <!-- Reference-photo gaps (img1–4) not already on the arm deck -->
    <body name="dress_compound_scope" pos="0.78 0.22 0.10">
      <geom type="box" size="0.055 0.045 0.015" {_vis("0.15 0.15 0.18 1",1,1)}/>
      <geom type="cylinder" size="0.012 0.07" pos="0 0 0.08" {_vis("0.92 0.92 0.94 1")}/>
      <geom type="box" size="0.035 0.022 0.018" pos="0 0.02 0.15" {_vis("0.12 0.12 0.14 1")}/>
    </body>
    <body name="dress_inverted_scope" pos="-0.05 0.22 0.08">
      <geom type="box" size="0.07 0.055 0.02" {_vis("0.55 0.58 0.62 1",1,1)}/>
      <geom type="box" size="0.05 0.04 0.006" pos="0 0 0.055" {_vis("0.35 0.38 0.42 1")}/>
      <geom type="cylinder" size="0.018 0.022" pos="0 0 0.028" {_vis("0.20 0.22 0.25 1")}/>
      <geom type="cylinder" size="0.022 0.018" pos="0 0 0.12" {_vis("0.25 0.28 0.32 1")}/>
      <geom type="box" size="0.022 0.014 0.007" pos="0 0 0.065" {_vis("0.85 0.90 0.95 0.45")}/>
      <geom type="box" size="0.018 0.010 0.003" pos="0 0 0.062" {_vis("0.90 0.35 0.40 0.7")}/>
    </body>
    <body name="dress_mini_cent" pos="0.78 -0.08 0.08">
      <geom type="cylinder" size="0.05 0.045" {_vis("0.95 0.95 0.96 1",1,1)}/>
      <geom type="cylinder" size="0.048 0.008" pos="0 0 0.05" {_vis("0.70 0.85 0.95 0.40")}/>
      <geom type="box" size="0.025 0.008 0.012" pos="0 -0.04 0.02" {_vis("0.15 0.25 0.40 1")}/>
    </body>
    <body name="dress_monitor" pos="-0.05 -0.32 0.14">
      <geom type="box" size="0.11 0.008 0.08" {_vis("0.08 0.10 0.14 1",1,1)}/>
      <geom type="box" size="0.10 0.004 0.07" pos="0 0.01 0" {_vis("0.25 0.55 0.75 1")}/>
      <geom type="box" size="0.08 0.03 0.005" pos="0 0.04 -0.10" {_vis("0.12 0.12 0.14 1")}/>
    </body>
    <!-- dress_mchannel retired: freejoint multichannel_pipette in lab_arm -->
    <body name="dress_petri" pos="0.48 0.22 0.025">
      <geom type="cylinder" size="0.038 0.006" {_vis("0.85 0.90 0.95 0.40")}/>
    </body>
    <body name="dress_blue_tubes" pos="0.62 -0.28 0.04">
      <geom type="box" size="0.055 0.04 0.018" {_vis("0.15 0.40 0.80 1",1,1)}/>
{tubes}
    </body>
    <body name="dress_hazard_bin" pos="0.78 -0.38 0.12">
      <geom type="cylinder" size="0.07 0.12" {_vis("0.85 0.12 0.10 1",1,1)}/>
      <geom type="box" size="0.035 0.004 0.028" pos="0 -0.07 0.04" {_vis("0.95 0.85 0.10 1")}/>
    </body>
    <body name="dress_stool" pos="0.20 -0.58 0.28">
      <geom type="cylinder" size="0.11 0.02" {_vis("0.95 0.95 0.96 1",1,1)}/>
      <geom type="cylinder" size="0.022 0.22" pos="0 0 -0.22" {_vis("0.70 0.72 0.75 1",1,1)}/>
    </body>
    <body name="dress_caution" pos="0.55 0.36 0.42">
      <geom type="box" size="0.045 0.004 0.045" {_vis("0.95 0.85 0.10 1")}/>
    </body>
    <body name="dress_beaker" pos="0.28 0.34 0.06">
      <geom type="cylinder" size="0.03 0.05" {_vis("0.75 0.88 0.95 0.40")}/>
      <geom type="cylinder" size="0.028 0.02" pos="0 0 -0.01" {_vis("0.25 0.45 0.85 0.55")}/>
    </body>
    <body name="dress_flask_amber" pos="0.48 0.34 0.07">
      <geom type="cylinder" size="0.025 0.06" {_vis("0.40 0.25 0.12 1")}/>
      <geom type="cylinder" size="0.018 0.015" pos="0 0 0.07" {_vis("0.35 0.20 0.10 1")}/>
    </body>
    <!-- Batch 2 arm-rim instruments -->
    <body name="dress_vortex" pos="0.72 0.22 0.06">
      <geom type="box" size="0.045 0.045 0.035" {_vis("0.15 0.15 0.18 1",1,1)}/>
      <geom type="cylinder" size="0.022 0.015" pos="0 0 0.045" {_vis("0.25 0.25 0.28 1")}/>
    </body>
    <body name="dress_thermocycler" pos="-0.08 0.05 0.08">
      <geom type="box" size="0.09 0.07 0.05" {_vis("0.88 0.89 0.91 1",1,1)}/>
      <geom type="box" size="0.07 0.05 0.015" pos="0 0.03 0.06" euler="-0.7 0 0" {_vis("0.25 0.35 0.55 1")}/>
      <geom type="box" size="0.05 0.035 0.008" pos="0 0 0.055" {_vis("0.70 0.72 0.75 1")}/>
    </body>
    <body name="dress_heat_block" pos="0.72 -0.32 0.05">
      <geom type="box" size="0.05 0.04 0.035" {_vis("0.25 0.28 0.32 1",1,1)}/>
      <geom type="box" size="0.04 0.03 0.01" pos="0 0 0.04" {_vis("0.55 0.40 0.25 1")}/>
    </body>
    <body name="dress_sharps" pos="0.78 0.32 0.08">
      <geom type="box" size="0.04 0.04 0.07" {_vis("0.95 0.85 0.15 1",1,1)}/>
      <geom type="box" size="0.03 0.003 0.025" pos="0 -0.045 0.02" {_vis("0.85 0.15 0.12 1")}/>
    </body>
    <!-- dress_cryobox retired: freejoint cryobox in lab_arm -->
    <body name="dress_culture_flask_loose" pos="0.55 0.28 0.03">
      <geom type="box" size="0.035 0.022 0.01" {_vis("0.85 0.90 0.95 0.45")}/>
      <geom type="box" size="0.030 0.018 0.004" pos="0 0 0.0" {_vis("0.90 0.35 0.40 0.7")}/>
      <geom type="cylinder" size="0.01 0.008" pos="0.03 0.02 0.015" {_vis("0.15 0.45 0.85 1")}/>
    </body>
    <body name="dress_nanodrop" pos="-0.05 -0.15 0.08">
      <geom type="box" size="0.055 0.04 0.04" {_vis("0.92 0.93 0.95 1",1,1)}/>
      <geom type="box" size="0.025 0.02 0.012" pos="0 0 0.05" {_vis("0.15 0.15 0.18 1")}/>
    </body>
    <body name="dress_hotplate" pos="0.32 0.22 0.05">
      <geom type="box" size="0.045 0.045 0.03" {_vis("0.25 0.25 0.28 1",1,1)}/>
      <geom type="cylinder" size="0.035 0.006" pos="0 0 0.035" {_vis("0.15 0.15 0.18 1")}/>
    </body>
    <body name="dress_ph_meter" pos="0.12 -0.35 0.08">
      <geom type="box" size="0.04 0.03 0.05" {_vis("0.92 0.93 0.95 1",1,1)}/>
      <geom type="cylinder" size="0.006 0.08" pos="0.05 0 0.04" {_vis("0.55 0.58 0.62 1")}/>
    </body>
    <!-- Batch 4 arm-rim: TC clutter proxies -->
    <!-- dress_pipette_aid retired: freejoint serological_pipette_aid in lab_arm -->
    <body name="dress_aspirator" pos="0.78 0.12 0.10">
      <geom type="cylinder" size="0.045 0.08" {_vis("0.75 0.88 0.95 0.45",1,1)}/>
      <geom type="cylinder" size="0.04 0.03" pos="0 0 -0.02" {_vis("0.90 0.35 0.45 0.7")}/>
    </body>
    <body name="dress_cell_counter" pos="-0.15 -0.05 0.08">
      <geom type="box" size="0.05 0.04 0.05" {_vis("0.92 0.93 0.95 1",1,1)}/>
      <geom type="box" size="0.03 0.005 0.02" pos="0 -0.045 0.02" {_vis("0.15 0.40 0.70 1")}/>
    </body>
    <body name="dress_t75" pos="0.62 0.28 0.03">
      <geom type="box" size="0.04 0.03 0.012" {_vis("0.85 0.90 0.95 0.5")}/>
      <geom type="cylinder" size="0.01 0.008" pos="0.035 0.02 0.01" {_vis("0.15 0.45 0.85 1")}/>
    </body>
    <body name="dress_qubit" pos="0.72 0.28 0.08">
      <geom type="box" size="0.035 0.035 0.045" {_vis("0.15 0.45 0.75 1",1,1)}/>
      <geom type="cylinder" size="0.012 0.015" pos="0 0 0.055" {_vis("0.25 0.25 0.28 1")}/>
    </body>
    <body name="dress_electroporator" pos="-0.18 0.18 0.08">
      <geom type="box" size="0.05 0.04 0.045" {_vis("0.92 0.93 0.95 1",1,1)}/>
      <geom type="box" size="0.03 0.005 0.02" pos="0 -0.045 0.02" {_vis("0.15 0.40 0.70 1")}/>
    </body>
    <body name="dress_bioanalyzer" pos="0.48 -0.35 0.08">
      <geom type="box" size="0.05 0.04 0.04" {_vis("0.92 0.93 0.95 1",1,1)}/>
      <geom type="box" size="0.025 0.005 0.018" pos="0 -0.045 0.015" {_vis("0.15 0.40 0.70 1")}/>
    </body>
    <!-- Batch 11: automated CE proxy (TapeStation class ≫ manual gel) -->
    <body name="dress_tapestation" pos="0.28 -0.35 0.10">
      <geom type="box" size="0.055 0.06 0.055" {_vis("0.92 0.93 0.95 1",1,1)}/>
      <geom type="box" size="0.028 0.005 0.022" pos="0 -0.065 0.02" {_vis("0.15 0.40 0.70 1")}/>
      <geom type="box" size="0.018 0.003 0.022" pos="0.02 0 0.05" {_vis("0.55 0.78 0.55 1")}/>
      <geom type="box" size="0.032 0.021 0.004" pos="-0.02 0.02 0.06" {_vis("0.85 0.88 0.92 1")}/>
    </body>
    <body name="dress_screentape" pos="0.40 -0.22 0.04">
      <geom type="box" size="0.022 0.003 0.028" {_vis("0.55 0.78 0.55 1")}/>
    </body>
    <body name="dress_speedvac" pos="-0.18 -0.28 0.08">
      <geom type="box" size="0.045 0.04 0.04" {_vis("0.88 0.89 0.91 1",1,1)}/>
      <geom type="cylinder" size="0.025 0.015" pos="0 0 0.05" {_vis("0.55 0.58 0.62 1")}/>
    </body>
"""


def write_assets() -> dict[str, Any]:
    """Write MJCF + gap JSON; return summary."""
    ASSET_XML.parent.mkdir(parents=True, exist_ok=True)
    GAP_JSON.parent.mkdir(parents=True, exist_ok=True)
    from biospatial_os.sim_mujoco.wetlab_overnight import (
        gap_entries_for_cycles,
        load_state,
    )
    from biospatial_os.sim_mujoco import wetlab_core_overnight as core_ov

    state = load_state()
    overnight_gaps = gap_entries_for_cycles(int(state.get("cycle", 0)))
    core_state = core_ov.load_state()
    core_gaps = core_ov.gap_entries()
    all_gaps = list(GAP_INVENTORY) + overnight_gaps + core_gaps
    xml = build_reference_xml()
    ASSET_XML.write_text(xml.strip() + "\n", encoding="utf-8")
    summary = {
        "gap_count": len(all_gaps),
        "static_gap_count": len(GAP_INVENTORY),
        "overnight_cycle": int(state.get("cycle", 0)),
        "core_overnight_cycle": int(core_state.get("cycle", 0)),
        "gaps": all_gaps,
        "asset_xml": str(ASSET_XML.relative_to(ROOT)).replace("\\", "/"),
        "sources": {
            "img1": "clinical island lab",
            "img2": "teaching biology bay (aquaria/skeletons/fume hood)",
            "img3": "multichannel pipette + 96-well",
            "img4": "inverted microscope + culture flask",
            "research": "NIH/UCSF/NCI wet-lab layout + equipment_registry heroes",
        },
        "batches": {
            "1_photos": "img1–4 visual props",
            "2_research": "BSC, cold alley, cycler, LH, safety, doors",
            "3_dense": "plate reader, qPCR, washers, cabinets, more stools/tanks",
            "4_tc_suite": "isolated TC suite + mol-bio corridor from web photos/SOPs",
            "5_imaging_farm": "confocal/flow/cryostat + ULT farm + autoclave + pedestrians",
            "6_genomics_climate": "cold/warm/dark + Sanger/MiSeq/NovaSeq + HPLC/FPLC",
            "7_gowning_auto": "PPE, cages, Hamilton, KingFisher, safety wall kit",
            "8_histology_radio": "paraffin, microtome, irradiator, Typhoon, scintillation",
            "9_plant_qc": "growth chamber, RI bench, PacBio/10x, epMotion, servers",
            "11_auto_qc": (
                "TapeStation 4150/4200 + QIAxcel + Fragment Analyzer 5200 + Femto/Proteo "
                "+ BluePippin + QIAcube + Echo + ASSIST PLUS + EL406/MultiFlo "
                "+ plate hotel/IncuCyte/Absolute Q (prefer automated CE ≫ slab gel)"
            ),
            "overnight": "procedural spiral modules (wetlab_overnight.py)",
        },
        "photo_sources": PHOTO_SOURCES,
        "prior_arm_cell_had": [
            "floor", "prep_bench", "centrifuge", "plate_hotel",
            "well_plate_0..3", "tube_rack", "tip_rack", "Franka Panda",
        ],
        "note": (
            "Full room → assets/mujoco/reference_wetlab.xml. "
            "Arm-cell fixed dressing via arm_dressing_fragment() "
            "(no freejoints; WP harness keyframes unchanged)."
        ),
    }
    GAP_JSON.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def load_reference_model():
    """Compile the reference room in MuJoCo (requires mujoco package)."""
    import mujoco

    write_assets()
    model = mujoco.MjModel.from_xml_path(str(ASSET_XML))
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    return model, data


if __name__ == "__main__":
    s = write_assets()
    print(f"Wrote {s['asset_xml']} with {s['gap_count']} gap items")
