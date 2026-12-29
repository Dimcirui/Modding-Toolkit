"""Conservative, name-based shortcuts for the MHWI avatar mesh checklist."""

import re
import unicodedata

# Match words rather than fragments ("chair" is not "hair", "eyelash" is not a garment).
_SPLIT = re.compile(r'(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|[^A-Za-z]+')
_BODY = set("body bodies face faces facial eyes eye iris pupils pupil tongue teeth tooth skin "
            "brow brows eyebrow eyebrows eyelash eyelashes lash lashes mouth lip lips head "
            "ear ears horn horns nails nail hands hand feet foot toes arms legs basebody".split())
_HAIR = set("hair hairs hairstyle hairstyles bangs bang fringe ponytail ponytails twintail "
            "twintails sidelock sidelocks ahoge pigtail pigtails braid braids".split())
_ADORNMENT = set("pin pins hairpin hairpins clip clips bow bows ribbon ribbons ornament ornaments "
                 "band bands accessory accessories acc tie ties scrunchie ring rings hat hairclip hairband hairtie".split())
_CLOTH = set("cloth clothes clothing dress dresses skirt skirts outfit outfits costume costumes "
             "garment jacket apron pants pant trouser trousers shoe shoes boot boots heel heels "
             "garter garterbelt glove gloves stocking stockings sock socks hoodie sleeve sleeves "
             "bra brassiere panties panty shirt shirts coat collar vest sweater underwear undergarment "
             "shorts tights leggings swimsuit bodysuit leotard corset uniform bikini blazer raincoat overcoat swimwear skirtpants bodystocking schooluniform "
             "suit tops bottoms sandals sneaker sneakers turtleneck undershirt underskirt "
             "cuff cuffs cardigan kimono".split())
_JOINED_HAIR = re.compile(r"(?:hair(?:base|short|long|back|front|side|bangs|tail|main|inner|outer|extension)"
                          r"|(?:base|short|long|back|front|side|main|inner|outer)hair)")
_BODY_TEXT = re.compile('素体|身体|身體|脸|臉|顔|眼|目元|眉|睫|肌|舌|耳朵|獣耳|兽耳|牛角|犄角')
_HAIR_TEXT = re.compile('髪|头发|頭髮|发型|髮型|刘海|瀏海|前发|前髮|后发|後髮|侧发|側髮|马尾|馬尾|发束|髮束|ヘア|머리카락')
_ACC_TEXT = re.compile('发饰|髮飾|髪飾|发箍|髮箍|发圈|发绳|发夹|髮夾|发带|髮帶|发卡|髮卡|缎带|飾|饰|リボン|ピン|アクセ|カチューシャ')
_CLOTH_TEXT = re.compile('衣|裙|鞋|靴|袖|裤|褲|袜|襪|服|エプロン|スカート|シャツ|パンツ|靴下|ドレス|ブラジャー|コート|ジャケット|ワンピース|タイツ|ニット|パーカー|ブーツ|下着|水着')


def category(name):
    """Return exactly one removable group, or '' when the mesh is unclear."""
    text = unicodedata.normalize("NFKC", name)
    words = set(_SPLIT.split(text.lower())) | {w.lower() for w in _SPLIT.split(text)}
    if _BODY_TEXT.search(text) or words & _BODY:
        return ""
    ornament = bool(words & _ADORNMENT or _ACC_TEXT.search(text))
    hair = bool(words & _HAIR or _HAIR_TEXT.search(text)
                or any(_JOINED_HAIR.fullmatch(w) for w in words)
                or ("tail" in words and words & {"pony", "twin", "pig"}))
    if ("tail" in words or "しっぽ" in text or "尾巴" in text) and not hair:
        if not ("cloth" in words and words & {"slit", "ribbon", "bow"}):
            return ""
    garment = bool(words & _CLOTH or _CLOTH_TEXT.search(text))
    if garment:
        # Outfit-specific ribbons and tail openings belong to the original outfit.
        return "CLOTHES" if not hair or ornament else ""
    if hair and not ornament:
        return "HAIR"
    return ""
