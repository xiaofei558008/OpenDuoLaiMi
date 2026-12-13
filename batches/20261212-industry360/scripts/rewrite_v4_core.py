#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v4: rewrite 360 industry songs — unique natural lyrics, line freq <= 3."""
import json, csv, hashlib, re, random
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path('/workspace/music-pipeline-20261212-industry360')
EXISTING = json.loads((ROOT/'scripts'/'existing_index.json').read_text())
EXISTING_TITLES = set(t.lower() for t in EXISTING['titles'])
EXISTING_LYRIC_HASHES = set(EXISTING['lyric_hashes'])
INDS = json.loads((ROOT/'scripts'/'industries_full.json').read_text())
random.seed(20261212)

# ---------------- line frequency guard ----------------
VOCAL = set('yeah hey oh ooh woo la-la 啦啦 嘿 耶 好 走 嗯 mm hmm nah'.split())

class Freq:
    def __init__(self, max_use=3):
        self.c = Counter()
        self.max_use = max_use
    def norm(self, s):
        return re.sub(r'\s+', ' ', s.strip())
    def allow(self, s):
        s = self.norm(s)
        if not s: return False
        if s.lower() in VOCAL or len(s) <= 3: return True
        return self.c[s] < self.max_use
    def use(self, s):
        s = self.norm(s)
        if s.lower() not in VOCAL and len(s) > 3:
            self.c[s] += 1
        return s
    def pick(self, options):
        for o in options:
            if self.allow(o):
                return self.use(o)
        # mutate
        for o in options:
            for suf in [' today', ' again', ' my friend', ' for real', ' 呀', ' 啦', ' 呢', ' 哦']:
                # language-appropriate
                cand = o + (suf if ('\u4e00' <= o[:1] <= '\u9fff' or any('\u4e00'<=ch<='\u9fff' for ch in o)) else suf if suf.startswith(' ') else ' today')
                if any('\u4e00'<=ch<='\u9fff' for ch in o):
                    if suf.startswith(' '): continue
                    cand = o + suf.strip()
                else:
                    if not suf.startswith(' '): continue
                    cand = o + suf
                if self.allow(cand):
                    return self.use(cand)
        # last resort unique
        o = options[0]
        n = 1
        while True:
            cand = f'{o} ·{n}'
            if self.allow(cand):
                return self.use(cand)
            n += 1

FREQ = Freq(3)

# ---------------- EN scene cards ----------------
# tools, verb phrases, scene images, pride angles — English

def en_card(ind):
    job = ind['industry_en']
    cat = ind['category']
    key = ind['key']
    # base by category
    CAT = {
        'food': {
            'tools': ['wooden spoon', 'hot pan', 'clean apron', 'cutting board'],
            'verbs': ['simmer', 'plate', 'taste', 'serve', 'chop', 'knead'],
            'scenes': ['steam curling to the ceiling', 'the lunch rush laughing back', 'a window seat going quiet after the first bite'],
        },
        'agriculture': {
            'tools': ['seed bag', 'irrigation hose', 'worn gloves', 'crate'],
            'verbs': ['sow', 'water', 'harvest', 'tie', 'carry'],
            'scenes': ['rows shining after rain', 'dawn fog lifting off the field', 'a basket filling one color at a time'],
        },
        'medicine': {
            'tools': ['chart', 'clean gloves', 'monitor light', 'quiet hallway'],
            'verbs': ['check', 'steady', 'explain', 'comfort', 'monitor'],
            'scenes': ['a worried face softening', 'morning rounds in soft shoes', 'numbers settling into the safe zone'],
        },
        'education': {
            'tools': ['marker', 'workbook', 'bell', 'classroom window'],
            'verbs': ['explain', 'cheer', 'sketch', 'listen', 'coach'],
            'scenes': ['hands shooting up with questions', 'sunlight on desk graffiti of ideas', 'the bell feeling like a high-five'],
        },
        'trades': {
            'tools': ['toolbox', 'measuring tape', 'work gloves', 'level'],
            'verbs': ['measure', 'fasten', 'sand', 'align', 'finish'],
            'scenes': ['sawdust dancing in a sunbeam', 'a door swinging true at last', 'the click when pieces fit'],
        },
        'manufacturing': {
            'tools': ['caliper', 'line headset', 'safety badge', 'tote'],
            'verbs': ['assemble', 'inspect', 'calibrate', 'pack', 'pass'],
            'scenes': ['stations humming in time', 'a green light after the test', 'boxes labeled and ready to roll'],
        },
        'tech': {
            'tools': ['keyboard', 'second monitor', 'sticky notes', 'terminal'],
            'verbs': ['ship', 'debug', 'refactor', 'deploy', 'review'],
            'scenes': ['tests flipping green', 'a quiet deploy at dusk', 'coffee cooling beside a clean diff'],
        },
        'arts': {
            'tools': ['sketchbook', 'soft light', 'script pages', 'camera strap'],
            'verbs': ['frame', 'revise', 'rehearse', 'color', 'cut'],
            'scenes': ['applause still in the walls', 'a take that finally breathes', 'paint drying into courage'],
        },
        'beauty': {
            'tools': ['brush', 'mirror', 'cape', 'clip'],
            'verbs': ['shape', 'blend', 'polish', 'refresh'],
            'scenes': ['a smile checking the mirror twice', 'clippings swept into a tiny galaxy', 'perfume of clean shampoo'],
        },
        'fashion': {
            'tools': ['fabric roll', 'pin cushion', 'dress form', 'sketch pen'],
            'verbs': ['drape', 'pin', 'fit', 'style'],
            'scenes': ['silk catching the shop light', 'a hem falling just right', 'runway nerves turning into stride'],
        },
        'retail': {
            'tools': ['price gun', 'shopping basket', 'receipt roll', 'display table'],
            'verbs': ['stock', 'greet', 'recommend', 'wrap'],
            'scenes': ['doors opening to the first customer', 'a tidy shelf like a fresh page', 'bags swinging out into sunshine'],
        },
        'logistics': {
            'tools': ['scanner', 'hand truck', 'route phone', 'label roll'],
            'verbs': ['scan', 'load', 'route', 'deliver'],
            'scenes': ['parcels lined like a city skyline', 'the last stop before dinner', 'a doorbell and a thank-you wave'],
        },
        'transport': {
            'tools': ['wheel', 'side mirror', 'transit card reader', 'dispatch radio'],
            'verbs': ['steer', 'signal', 'board', 'arrive'],
            'scenes': ['city lights threading the windshield', 'a smooth stop at the curb', 'passengers exhaling into the day'],
        },
        'hospitality': {
            'tools': ['key card', 'tray', 'guest book', 'lobby flowers'],
            'verbs': ['welcome', 'refresh', 'guide', 'settle'],
            'scenes': ['luggage rolling over quiet marble', 'turndown light like a small moon', 'a map unfolded with a smile'],
        },
        'public': {
            'tools': ['radio', 'badge', 'flashlight', 'notebook'],
            'verbs': ['patrol', 'assist', 'clear', 'reassure'],
            'scenes': ['a street exhaling after rush hour', 'orange vests bright as citrus', 'a thank-you from a stranger'],
        },
        'science': {
            'tools': ['lab notebook', 'glass pipette', 'sample tray', 'whiteboard'],
            'verbs': ['measure', 'observe', 'record', 'test'],
            'scenes': ['graphs blooming into a pattern', 'goggles fogged with curiosity', 'a hypothesis earning its keep'],
        },
        'engineering': {
            'tools': ['blueprint', 'hard hat', 'laser measure', 'site tablet'],
            'verbs': ['design', 'verify', 'stake', 'stress-test'],
            'scenes': ['rebar like handwriting in concrete', 'a span locking into place', 'wind testing a careful plan'],
        },
        'energy': {
            'tools': ['meter', 'insulated gloves', 'panel wrench', 'status screen'],
            'verbs': ['balance', 'switch', 'monitor', 'restore'],
            'scenes': ['city windows answering the grid', 'blades turning clean air into power', 'a blackout ending in cheers'],
        },
        'finance': {
            'tools': ['ledger', 'secure badge', 'calculator', 'client folder'],
            'verbs': ['balance', 'advise', 'audit', 'protect'],
            'scenes': ['columns adding up clean', 'a plan that lets someone sleep', 'glass doors opening on payday calm'],
        },
        'business': {
            'tools': ['laptop', 'standup board', 'calendar', 'notebook'],
            'verbs': ['align', 'pitch', 'ship', 'follow up'],
            'scenes': ['sticky notes like a constellation', 'a yes that unlocks the week', 'inbox zero feeling like sunset'],
        },
        'sports': {
            'tools': ['whistle', 'stopwatch', 'water bottle', 'tape'],
            'verbs': ['drill', 'spot', 'race', 'recover'],
            'scenes': ['sneakers squeaking a happy argument', 'a personal best blinking on the board', 'high-fives sticking in the air'],
        },
        'service': {
            'tools': ['toolkit', 'work order', 'step stool', 'multimeter'],
            'verbs': ['diagnose', 'replace', 'tighten', 'test'],
            'scenes': ['a machine humming like itself again', 'a hallway smelling like lemon and done', 'the customer laughing with relief'],
        },
    }
    base = CAT.get(cat, CAT['service'])
    # specialize first tool with job hint
    tools = list(base['tools'])
    verbs = list(base['verbs'])
    scenes = list(base['scenes'])
    # key-specific overlays
    SPEC = {
        'farmer': (['hoe', 'seed pouch', 'irrigation ditch'], ['till', 'sow', 'harvest'], ['wheat nodding like a choir', 'mud smiling on my boots', 'crows negotiating the scarecrow']),
        'baker': (['oven mitts', 'proofing basket', 'flour dust'], ['knead', 'score', 'pull loaves'], ['crust singing as it cools', 'butter melting into patience', 'the shop bell tasting like breakfast']),
        'barista': (['portafilter', 'milk pitcher', 'tamp'], ['pull', 'steam', 'pour'], ['crema like a tiny sunset', 'names written in marker hope', 'the morning line learning to breathe']),
        'nurse': (['badge reel', 'soft sneakers', 'vitals cuff'], ['round', 'steady', 'reassure'], ['curtains whispering privacy', 'a fever chart leaning kinder', 'night shift coffee and courage']),
        'teacher': (['colored chalk', 'seating chart', 'picture books'], ['explain', 'listen', 'cheer'], ['windows fogged with brainstorm', 'a shy answer finding volume', 'backpacks thumping like drums']),
        'roofer': (['nail gun', 'harness', 'shingle stack'], ['align', 'nail', 'seal'], ['ridge line cutting blue sky', 'wind testing my balance kindly', 'rain deciding to go elsewhere']),
        'lawyer': (['brief case', 'tabs', 'hearing notes'], ['argue', 'negotiate', 'file'], ['wood-paneled morning light', 'a clause unlocking fairness', 'handshakes after hard truth']),
        'software_engineer': (['mechanical keyboard', 'PR checklist', 'staging link'], ['commit', 'review', 'deploy'], ['CI glowing polite green', 'rubber duck debugging buddy', 'latency falling like a curtain']),
        'firefighter': (['helmet', 'hose line', 'thermal cam'], ['advance', 'ventilate', 'rescue'], ['sirens writing red commas', 'smoke giving up its secrets', 'a family counting heads outside']),
        'warehouse': (['pallet jack', 'scan gun', 'rack labels'], ['slot', 'pick', 'stage'], ['high racks like quiet cliffs', 'shrink wrap flashing silver', 'the last tote clicking shut']),
        'surveyor': (['tripod', 'prism', 'field book'], ['sight', 'mark', 'map'], ['flags fluttering on a new lot', 'numbers kissing the landscape', 'a baseline drawn in dew']),
        'pe_teacher': (['whistle', 'cones', 'softball bag'], ['warm up', 'relay', 'cheer'], ['asphalt shimmering with relays', 'jump ropes drawing circles', 'everyone finishing somehow proud']),
        'orthopedist': (['imaging screen', 'brace', 'casting saw'], ['align', 'set', 'coach recovery'], ['an x-ray telling a hopeful story', 'crutches learning new choreography', 'first unassisted steps']),
        'gas_tech': (['detector', 'valve key', 'soap spray'], ['sniff-test', 'tighten', 'purge'], ['meter needle behaving', 'kitchen smelling like normal again', 'a blue flame standing polite']),
        'flight_attendant': (['galley cart', 'demo seatbelt', 'passenger list'], ['brief', 'serve', 'settle'], ['seatbelt chime like a hello', 'clouds under the wing like laundry', 'a nervous flyer laughing again']),
        'tiler': (['wet saw', 'notched trowel', 'spacers'], ['spread', 'set', 'grout'], ['tiles clicking into a clean grid', 'grout lines like handwriting', 'a floor reflecting window sky']),
        'pilot': (['yoke', 'checklist', 'headset'], ['taxi', 'rotate', 'descend'], ['runway lights like a necklace', 'clouds stacked like clean linen', 'wheels kissing asphalt soft']),
        'librarian': (['book cart', 'date stamp', 'reading nook'], ['shelve', 'recommend', 'hush-help'], ['spines lined like a skyline', 'a kid gasping at page four', 'afternoon dust in gold bars']),
        'circular_economy': (['sorting gloves', 'material ledger', 'bale straps'], ['divert', 'redesign', 'reclaim'], ['yesterday’s scrap becoming tomorrow’s frame', 'a warehouse of second chances', 'labels reading born again']),
        'linguist': (['recorder', 'IPA chart', 'field notes'], ['transcribe', 'compare', 'listen'], ['tongues unfolding like maps', 'a sound caught in amber ink', 'grammar smiling in the wild']),
        'electrician': (['voltage tester', 'wire strippers', 'fish tape'], ['trace', 'land', 'energize'], ['breaker panel like a tidy city', 'the first lamp agreeing to glow', 'sparks kept politely in theory']),
        'chef': (['wok ladle', 'tasting spoon', 'ticket rail'], ['sear', 'toss', 'pass'], ['tickets fluttering like little flags', 'oil shimmering before the garlic', 'the pass window framing pride']),
        'doctor': (['stethoscope', 'tablet chart', 'exam light'], ['listen', 'diagnose', 'explain'], ['heartbeat translated into hope', 'a plan written in plain words', 'clinic plants leaning toward light']),
        'truck_driver': (['logbook', 'CB radio', 'load straps'], ['secure', 'roll', 'deliver'], ['highway dawn in the side mirror', 'diesel and coffee friendship', 'a dock door yawning open']),
        'courier': (['delivery bag', 'scan phone', 'bike lock'], ['weave', 'buzz', 'hand off'], ['elevator racing a deadline kindly', 'a signature that looks like relief', 'street trees high-fiving the helmet']),
        'plumber': (['pipe wrench', 'snake', 'sealant'], ['clear', 'sweat-join', 'pressure-test'], ['water remembering its manners', 'a sink singing instead of sobbing', 'basement air turning fresh']),
        'carpenter': (['circular saw', 'speed square', 'clamps'], ['rip', 'join', 'plane'], ['pine smelling like new rooms', 'a joint closing without argument', 'shavings curled like confetti']),
        'hairstylist': (['shears', 'blow dryer', 'section clips'], ['layer', 'texturize', 'style'], ['mirror fog writing temporary art', 'snips keeping a bright beat', 'someone standing taller leaving']),
        'photographer': (['prime lens', 'reflector', 'shutter'], ['focus', 'click', 'chase light'], ['golden hour pouring on a cheekbone', 'a candid that tells the truth kindly', 'memory cards heavy with joy']),
        'dentist': (['mouth mirror', 'polisher', 'fluoride tray'], ['clean', 'fill', 'coach'], ['mint fogging the room cheerfully', 'a smile rehearsing its comeback', 'the chair leaning back like a beach']),
        'vet': (['treat pouch', 'otoscope', 'soft muzzle'], ['palpate', 'vaccinate', 'soothe'], ['tails tapping Morse code thanks', 'a carrier unzipping into bravery', 'waiting-room posters of heroes']),
        'mechanic': (['torque wrench', 'creeper', 'OBD reader'], ['diagnose', 'replace', 'road-test'], ['bay doors framing a blue day', 'an engine finding its old song', 'keys returned with a grin']),
        'architect': (['trace paper', 'scale ruler', 'site photos'], ['sketch', 'revise', 'walk the build'], ['models casting tiny honest shadows', 'a stair that wants to be climbed', 'light drawn as a material']),
        'judge': (['gavel rest', 'bench notes', 'statute book'], ['weigh', 'listen', 'rule'], ['morning light on seal and wood', 'fairness spoken without theater', 'a courtroom exhaling into order']),
        'paramedic': (['med bag', 'stretcher latch', 'lead stickers'], ['assess', 'stabilize', 'transport'], ['siren painting the blocks red-blue', 'vitals climbing back toward okay', 'ER doors parting like curtains']),
        'cleaner': (['microfiber', 'cart', 'neutral cleaner'], ['wipe', 'buff', 'reset'], ['glass disappearing into sky again', 'floors reflecting brave shoes', 'the room smelling like restart']),
        'postman': (['mail satchel', 'rubber bands', 'doorbell list'], ['sort', 'loop', 'slip'], ['letters soft as small promises', 'a dog negotiating a truce', 'porch flags nodding hello']),
        'actor': (['highlighted script', 'wardrobe rack', 'spike marks'], ['rehearse', 'hit mark', 'listen'], ['dust in the followspot', 'a scene partner’s eyes saying trust', 'curtain call bouncing like rain']),
        'musician': (['capo', 'setlist', 'DI box'], ['tune', 'count in', 'soar'], ['monitors humming friendly', 'a chorus landing in the chest', 'merch table high-fives after']),
        'data_analyst': (['SQL tab', 'dashboard', 'csv scar'], ['clean', 'join', 'visualize'], ['outliers waving from the chart', 'a trendline learning manners', 'slides that finally make sense']),
        'ux_designer': (['figma file', 'sticky pack', 'prototype link'], ['map', 'test', 'iterate'], ['user quotes pinned like stars', 'a flow losing three taps', 'delight hiding in microcopy']),
        'solar_tech': (['torque bits', 'harness', 'string inverter'], ['mount', 'land wires', 'commission'], ['roof gravel under careful knees', 'panels drinking noon', 'the meter spinning kinder']),
        'sanitation': (['grabber', 'hopper lever', 'hi-vis'], ['sweep', 'lift', 'rinse'], ['pre-dawn streets getting their face washed', 'trash becoming a tidy absence', 'gulls reviewing the work']),
        'midwife': (['doppler', 'warm towels', 'birth ball'], ['coach', 'catch', 'protect'], ['a room dim as a promise', 'counting between waves', 'a first cry rewriting the air']),
        'dj': (['controller', 'headphone', 'crate digs'], ['blend', 'drop', 'read the floor'], ['bass hugging the ribs', 'hands cutting shapes in haze', 'sunrise still dancing somehow']),
        'embroiderer': (['hoop', 'silk floss', 'needle book'], ['stitch', 'knot', 'shade'], ['flowers blooming from plain cloth', 'a thimble flashing code', 'heirloom quiet in the making']),
        'beekeeper': (['smoker', 'hive tool', 'veil'], ['inspect', 'spin honey', 'requeen'], ['comb glowing like tiny windows', 'hum becoming a hymn', 'jars labeled with summer']),
        'subway_driver': (['master controller', 'tripcock', 'PA'], ['notch', 'dwell', 'announce'], ['tunnel rings flickering past', 'platform faces blooming open', 'doors timing a city’s heartbeat']),
        'psychologist': (['tissue box', 'intake form', 'soft lamp'], ['reflect', 'name', 'hold space'], ['silence doing useful work', 'a breakthrough arriving sideways', 'window plant leaning in to listen']),
        'cnc_operator': (['tool setter', 'vise', 'coolant nozzle'], ['zero', 'run', 'debur'], ['chips curling like silver ribbon', 'tolerance smiling inside the spec', 'finished parts warm as bread']),
        'tour_guide': (['mic flag', 'itinerary', 'city map'], ['gather', 'storytell', 'pace'], ['selfie sticks like sunflowers', 'a plaza echoing footsteps', 'history wearing comfortable shoes']),
        'insurance_agent': (['policy binder', 'claim checklist', 'tablet'], ['explain', 'cover', 'follow through'], ['fine print turning into plain talk', 'a storm plan before the clouds', 'relief signed on page two']),
        'yoga_instructor': (['mat roll', 'strap', 'playlist'], ['cue', 'modify', 'ground'], ['breath braiding the room together', 'hips melting toward the floorboards', 'namaste that actually means thanks']),
        'blacksmith': (['hammer', 'tongs', 'coal fire'], ['heat', 'strike', 'quench'], ['anvil ringing a bright bell', 'sparks like portable stars', 'iron learning a new name']),
        'radiologist': (['PACS station', 'lead apron', 'positioning sponge'], ['scan', 'window', 'report'], ['slices stacking into clarity', 'a shadow named and tamed', 'clinicians nodding at the find']),
        'mover': (['dolly', 'blanket wrap', 'truck ramp'], ['lift', 'strap', 'place'], ['sofa pirouetting through a doorway', 'boxes labeled kitchen joy', 'a new address learning voices']),
        'call_center': (['headset', 'knowledge base', 'ticket queue'], ['listen', 'resolve', 'confirm'], ['hold music losing the duel', 'a password reset tasting like freedom', 'CSAT blooming green']),
        'marine': (['bosun whistle', 'line coil', 'chartplotter'], ['cast off', 'stand watch', 'dock'], ['salt writing white on rails', 'horizon staying honest', 'harbor lights practicing welcome']),  # sailor
        'sailor': (['bosun whistle', 'line coil', 'chartplotter'], ['cast off', 'stand watch', 'dock'], ['salt writing white on rails', 'horizon staying honest', 'harbor lights practicing welcome']),
        'potter': (['wheel', 'rib', 'kiln shelves'], ['center', 'pull', 'glaze'], ['clay rising into a bowl’s idea', 'slip trailing like handwriting', 'bisque waiting for color weather']),
        'optometrist': (['phoropter', 'trial lens', 'Snellen chart'], ['refract', 'fit', 'advise'], ['letters sharpening into gossip', 'frames choosing a face', 'the world returning its edges']),
        'hotel_receptionist': (['PMS screen', 'key envelope', 'bell desk'], ['check in', 'upgrade', 'direct'], ['suitcase wheels on marble rhythm', 'local tips whispered like treasure', 'welcome drink catching lobby sun']),
        'wind_tech': (['torque multiplier', 'yaw brake', 'climb assist'], ['ascend', 'service', 'lubricate'], ['nacelle view of quilted fields', 'blades whooshing a clean metronome', 'grease under nails like badges']),
        'journalist': (['recorder', 'press badge', 'shot list'], ['ask', 'verify', 'file'], ['deadline wind at the back', 'a quote that carries water', 'the public getting a clear window']),
        'barber': (['clippers', 'straight razor', 'hot towel'], ['fade', 'line up', 'dust off'], ['neck brush like a soft cymbal', 'bay rum opening the room', 'someone recognizing themselves']),
        'kindergarten': (['glue stick', 'circle carpet', 'name tags'], ['sing', 'count', 'band-aid'], ['glitter surviving every wash', 'a block tower earning applause', 'nap mats blooming into quiet']),
        'civil_servant': (['service number', 'stamp', 'queue display'], ['process', 'clarify', 'approve'], ['forms becoming finished stories', 'a window that actually helps', 'afternoon numbers ticking down kindly']),
        'esports': (['tournament keyboard', 'team jersey', 'vod timeline'], ['scrim', 'call', 'clutch'], ['crowds in earpro foam', 'a clean ace lighting chat', 'coaches drawing win conditions']),
        'shoemaker': (['last', 'awl', 'burnishing iron'], ['stitch', 'welt', 'polish'], ['leather warming under palms', 'soles ready for new miles', 'shop bell and cobbler pride']),
        'astronaut': None,
        'dietitian': (['food scale', 'exchange list', 'meal sketch'], ['balance', 'coach', 'celebrate'], ['plates painted with color goals', 'a pantry reorganized into ease', 'labs trending friendlier']),
        'stagehand': (['comm headset', 'sandbag', 'spike tape'], ['set', 'strike', 'fly'], ['blackouts full of competent ghosts', 'a couch flying on cue', 'bravos landing on invisible work']),
        'real_estate': (['lockbox', 'flyer stack', 'measuring app'], ['show', 'stage', 'close'], ['open-house cookies doing diplomacy', 'closet space becoming a selling point', 'keys changing hands in sunlight']),
        'animator': (['drawing tablet', 'onion skin', 'render queue'], ['key', 'inbetween', 'polish'], ['a blink selling the soul', 'timeline scrubbing through joy', 'characters waving from take 12']),
        'sewer': None,
        'seamstress': (['sewing machine', 'tailor chalk', 'seam ripper'], ['baste', 'ease', 'press'], ['thread cones like candy towers', 'a waistband finding home', 'steam lifting a wrinkle’s opinion']),
        'customs': (['scanner lane', 'declaration form', 'K9 partner'], ['inspect', 'clear', 'protect'], ['suitcases telling honest stories', 'stamps snapping like applause', 'borders kept bright and fair']),
        'meteorologist': (['radar loop', 'sounding chart', 'green screen'], ['model', 'warn', 'broadcast'], ['isobars curling into advice', 'an umbrella forecast high-fived', 'sun returning on schedule mostly']),
        'pharmacist': (['counting tray', 'amber bottles', 'leaflet rack'], ['verify', 'counsel', 'dispense'], ['pills lined like tidy planets', 'interactions caught before trouble', 'a med sync saving someone’s week']),
        'welder': (['hood', 'rod oven', 'chipping hammer'], ['strike arc', 'weave', 'grind'], ['molten lace joining thick will', 'shop radio under crackle', 'beads neat as handwriting']),
        'social_worker': (['resource binder', 'transit card', 'case notes'], ['advocate', 'connect', 'follow up'], ['a family finding one more option', 'waiting rooms becoming less lonely', 'referrals that actually answer']),
        'florist': (['floral snips', 'oasis block', 'ribbon spool'], ['strip', 'spiral', 'wrap'], ['buckets of color gossiping', 'a bouquet solving a sorry', 'petals riding the delivery bike']),
        'bus_driver': (['fare box', 'stop list', 'kneeler button'], ['pull in', 'kneel', 'call stops'], ['students thundering upstairs cheerfully', 'rain on the windshield like jazz', 'the route memorized in muscle']),
        'ui_designer': (['component library', 'contrast checker', 'export folder'], ['align', 'space', 'ship icons'], ['pixels sitting up straight', 'dark mode glowing friendly', 'a button that wants to be pressed']),
        'security_guard': (['tour log', 'radio clip', 'flashlight'], ['tour', 'badge-check', 'lock up'], ['lobby fountain keeping time', 'cameras watching kindly', 'closing checklist tasting like calm']),
        'physio': (['theraband', 'plinth', 'goniometer'], ['mobilize', 'strengthen', 'homework'], ['a knee bending farther today', 'sweat as progress glitter', 'stairs becoming ordinary again']),
        'mason': (['trowel', 'line block', 'mixer'], ['butter', 'course', 'tool joints'], ['brick smelling like wet earth', 'a wall rising honest and plumb', 'mortar thumbprints of care']),
        'podcast_host': (['boom arm', 'episode outline', 'edit markers'], ['interview', 'laugh', 'publish'], ['waveform looking like a skyline', 'a guest forgetting the mic', 'downloads climbing with sunrise']),
        'arborist': (['climbing line', 'pole saw', 'chipper'], ['rig', 'prune', 'chip'], ['canopy wind in my teeth', 'a hazard limb coming down gentle', 'mulch circles like tree hugs']),
        'bank_teller': (['cash drawer', 'counterfeit pen', 'customer screen'], ['count', 'verify', 'smile-send'], ['bills stacking into neat trust', 'a first account for a teen', 'coin rolls heavy with ordinary life']),
        'makeup_artist': (['palette', 'beauty blender', 'setting spray'], ['prime', 'contour', 'set'], ['brush taps like soft drums', 'lashes lifting a whole mood', 'continuity photos matching joy']),
        'env_eng': (['sample cooler', 'SCADA view', 'permit binder'], ['treat', 'monitor', 'report'], ['water leaving clearer than it came', 'filters doing quiet heroics', 'a river thanked by data']),
        'nail_tech': (['e-file', 'gel lamp', 'art brush'], ['shape', 'paint', 'cure'], ['tiny florals on a pinky', 'lamp light like a tiny sun', 'hands leaving ready to wave']),
        'historian': (['archive gloves', 'acid-free folder', 'citation cards'], ['corroborate', 'narrate', 'footnote'], ['dust smelling like centuries', 'a diary unlocking a street name', 'lectures that feel like time travel']),
        'delivery': (['insulated box', 'phone mount', 'rain cover'], ['pick up', 'weave', 'hand over'], ['soup still steaming at the door', 'apartment buzzers like a song', 'five-star for being human-fast']),
        'glassblower': (['blowpipe', 'marver', 'glory hole'], ['gather', 'blow', 'anneal'], ['glass ballooning into a planet', 'color cane twisting secrets', 'annealer ticking like a heart']),
        'hr': (['offer letter', 'interview rubric', 'onboarding checklist'], ['screen', 'welcome', 'coach'], ['a new badge still warm', 'values poster that isn’t wallpaper', 'someone’s first day nerves softening']),
        'lifeguard': (['rescue tube', 'umbrella chair', 'whistle lanyard'], ['scan', 'rescue', 'prevent'], ['lane lines wavering like music', 'a kid’s first deep-end bravery', 'sunscreen and responsibility']),
        'product_manager': (['roadmap', 'user story', 'metrics board'], ['prioritize', 'align', 'ship'], ['tradeoffs drawn without drama', 'a launch checklist all green', 'customers using it wrong delightfully']),
        'sculptor': (['chisel', 'calipers', 'armature'], ['carve', 'rasp', 'patina'], ['stone giving up a shoulder', 'dust making a weather system', 'negative space doing the talking']),
        'accountant': (['trial balance', 'reconcile tabs', 'audit trail'], ['journal', 'tie-out', 'close'], ['debits behaving themselves', 'month-end becoming a finish line', 'books clean enough to whistle']),
        'coach_sports': (['whiteboard marker', 'practice plan', 'med kit'], ['drill', 'sub', 'pep-talk'], ['scrimmage dust in sun shafts', 'a timeout rewriting courage', 'bus rides full of bad singing']),
    }
    if key in SPEC and SPEC[key]:
        tools, verbs, scenes = SPEC[key]
    # pride angles unique-ish
    pride = [
        f'work that leaves the day better',
        f'care you can point to',
        f'skill wearing a sunny face',
        f'ordinary magic done on purpose',
        f'a craft that feeds the town',
    ]
    return {
        'job': job,
        'tools': tools,
        'verbs': verbs,
        'scenes': scenes,
        'pride': pride[sum(ord(c) for c in key) % len(pride)],
        'cat': cat,
        'key': key,
    }

print('en_card ok', en_card(INDS[0])['tools'][:2])
