
import re
ALIASES={'idle':('idle','stand','rest','breathe','breath','survey','look','alert','static'),
'walk':('walk','trot','march'),'run':('run','gallop','sprint','dash'),
'hop':('jump','hop','leap','bounce'),'sit':('sit','sleep','lie','crouch'),
'pet_react':('pet','react','happy','yes','wave','eat','attack','bite','nod')}
def parse_clips(names):
    def tokens(name):
        return re.sub(r'([a-z])([A-Z])',r'\1 \2',name).lower()
    return {a:min(matches,key=lambda n:(len(n),n)) for a,terms in ALIASES.items()
            if (matches:=[n for n in names if any(re.search(r'(?<![a-z])'+t+r'(?:ing|s)?(?![a-z])',tokens(n)) for t in terms)])}
