#!/usr/bin/env python3
"""
The attacks rows in plain English (round 119b, asked 30 September 2026).

The owner's collection Attacks On Activists was read into attacks/*.geojson
(round 110b). Those files keep each source's own words: the Land of
Resistance database in Spanish, the Indigenous Missionary Council (CIMI) and
the Pastoral Land Commission (CPT) in Portuguese, Front Line Defenders' saved
pages partly in Arabic, Russian and Turkish, Brazil's states as two-letter
codes, and the Land of Resistance's record dates as spreadsheet numbers. Here
each file is written again under attacks/plain/, with:

  - every short label (kinds of attack, what was defended, against what, the
    victims' occupations, Front Line Defenders' rights and violations tags) in
    English, from a table of the sources' own terms written for this map;
  - every longer text (descriptions, circumstances, what the defender did)
    machine-translated into English with Argos Translate (open-source, run
    here, nothing sent to any service), the original kept beside it as
    published; a text not yet translated keeps its original and says so. The
    translations are kept in attacks/plain/translations.json, so each day's
    run only translates what is new, within a time budget;
  - Brazil's two-letter state codes as the states' names (the code kept);
  - the Land of Resistance's record dates as dates ("added to the database on");
  - CIMI's cases with a family of violence (against land and property, against
    the person, by the state's neglect, against isolated peoples), from the
    report chapter each case was printed under, else from its kind;
  - the CPT's areas in land conflict drawn as their municipality's area
    (geoBoundaries' CGAZ municipal boundaries, from the owner's
    WelcomeToYourGalaxy/cgaz-boundaries copy), one shape per municipality and
    year, with the conflicts, families and hectares in it; rows that name only
    a state are drawn as the state.

Nothing is dropped: every record and every field of the source files is in
the new files.

Daily (it only translates what is new).
"""
import datetime, gzip, hashlib, json, math, os, pathlib, re, subprocess, sys, time, unicodedata, urllib.request

SRC = pathlib.Path("attacks")
OUT = SRC / "plain"
CACHE = OUT / "translations.json"
BUDGET = float(os.environ.get("ATTACKS_TRANSLATE_MINUTES", "110")) * 60
CGAZ = "https://raw.githubusercontent.com/WelcomeToYourGalaxy/cgaz-boundaries/main/"
UA = {"User-Agent": "Culprits atlas build (github.com/WelcomeToYourGalaxy)"}
LANG_NAME = {"pt": "Portuguese", "es": "Spanish", "ar": "Arabic", "ru": "Russian", "tr": "Turkish", "fr": "French"}

STATES = {"AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal",
          "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul", "MG": "Minas Gerais",
          "PA": "Pará", "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
          "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins"}
COUNTRIES = {"BR": "Brazil", "HN": "Honduras", "CO": "Colombia", "MX": "Mexico", "GT": "Guatemala", "EC": "Ecuador", "PE": "Peru",
             "AR": "Argentina", "BO": "Bolivia", "PA": "Panama", "VE": "Venezuela", "CL": "Chile", "PY": "Paraguay", "NI": "Nicaragua",
             "SV": "El Salvador", "CR": "Costa Rica", "UY": "Uruguay"}

# The sources' own short terms, in English (written for this map; whole values only).
TERMS = {
    # Land of Resistance (Spanish)
    "persona": "Person", "organización": "Organisation", "comunidad": "Community", "hombre": "Man", "mujer": "Woman",
    "no aplica": "Does not apply", "sin información": "No information", "sin informacion": "No information", "lgbt": "LGBT",
    "sí": "Yes", "si": "Yes", "no": "No", "no autodeterminación": "Does not identify with an ethnic community",
    "not found": "Not found in the record", "varias etnias": "Several peoples", "afrodescendiente": "Afro-descendant",
    "tierra": "Land", "agua": "Water", "bosque": "Forest", "especies": "Species", "aire": "Air",
    "agroindustria": "Agribusiness", "minería": "Mining", "infraestructura": "Infrastructure", "forestal": "Forestry and plantations",
    "hidroeléctrica": "Hydroelectric dams", "tala": "Logging", "narcotráfico": "Drug trafficking", "hidrocarburos": "Oil and gas",
    "energía": "Energy", "pesquería": "Fishing industry", "especulación inmobiliaria": "Property speculation",
    "caza / tráfico biodiversidad": "Hunting and wildlife trafficking", "residuos": "Waste", "turismo": "Tourism",
    "amenaza": "Threat", "asesinato": "Killing", "acoso judicial": "Judicial harassment", "ataque directo": "Direct attack",
    "criminalización / estigmatización": "Criminalisation or stigmatisation", "otro": "Other", "desplazamiento": "Forced displacement",
    "desaparecido": "Disappeared", "violencia sexual": "Sexual violence", "sin investigación": "Not investigated",
    "investigación": "Under investigation", "sentencia": "Court ruling", "indulto": "Pardoned",
    "campesino": "Peasant farmer", "campesina": "Peasant farmer", "indígena": "Indigenous", "liderazgo indígena": "Indigenous leadership",
    "liderazgo": "Leadership", "agricultor": "Farmer", "pescador": "Fisher", "ama de casa": "Homemaker",
    "liderazgo afro_quilombolo": "Afro-descendant or quilombola leadership", "líder indígena": "Indigenous leader",
    "afro_quilombolo": "Afro-descendant or quilombola", "asentado": "Land-reform settler", "asentada": "Land-reform settler",
    "poseedor": "Land occupant (posseiro)", "sin tierra": "Landless worker", "ambientalista": "Environmentalist",
    "ribereño": "River-dweller", "ribereña": "River-dweller", "defensora": "Defender", "defensor": "Defender", "activista": "Activist",
    "líder afro": "Afro-descendant leader", "abogado": "Lawyer", "abogada": "Lawyer", "agente pastoral": "Pastoral agent",
    "no información": "No information", "no hay información": "No information", "extractivista": "Forest gatherer (extractivist)",
    "jornalero": "Day labourer", "docente": "Teacher", "comerciante": "Trader", "sacerdote": "Priest", "gobernador indígena": "Indigenous governor",
    "estudiante": "Student", "miembro": "Member", "integrante": "Member", "miembra": "Member", "presidente": "President", "presidenta": "President",
    "cacique indígena": "Indigenous chief", "cacique": "Chief", "gobernador": "Governor", "gobernadora": "Governor", "líder": "Leader",
    "representante legal": "Legal representative", "dirigente": "Leader", "coordinadora": "Coordinator", "coordinador": "Coordinator",
    "vocero": "Spokesperson", "vocera": "Spokesperson", "vicepresidente": "Vice-president", "fundador": "Founder", "fundadora": "Founder",
    "ex gobernador": "Former governor", "exgobernador": "Former governor", "vocal": "Board member", "directivo": "Board member",
    "directiva": "Board member", "expresidente": "Former president", "comunero": "Community member", "director": "Director",
    "secretario": "Secretary", "secretaria": "Secretary", "fiscal": "Auditor", "miembro directivo": "Board member",
    "coordinador general": "General coordinator", "guardaparques": "Park ranger", "miembro del movimiento": "Member of the movement",
    "reportería": "Own reporting", "prensa": "Press", "reportes periodísticos": "News reports",
    # Land of Resistance: jobs and posts the translation model could not put into English
    "policía comunitario (cargo tradicional)": "Community police officer (traditional post)",
    "líder social y ambiental": "Social and environmental leader",
    "miembro de junta de acción comunal": "Member of a community action board",
    "funcionario público ambiental": "Public servant, environment",
    "médica tradicional": "Traditional healer",
    "médico tradicional": "Traditional healer",
    "ingeniero": "Engineer",
    "ingeniero forestal": "Forestry engineer",
    "albañil": "Bricklayer",
    "profesor": "Teacher",
    "maestra": "Teacher",
    "líder campesino": "Peasant leader",
    "periodista": "Journalist",
    "barbero": "Barber",
    "activistas": "Activists",
    "campesinos": "Peasant farmers",
    "comunidad indígena": "Indigenous community",
    "biólogo": "Biologist",
    "enfermero": "Nurse",
    "carpintero": "Carpenter",
    "artesano": "Craftsperson",
    "ama de casa y agricultura": "Homemaker and farming",
    "funcionario público": "Public servant",
    "educador intercultural": "Intercultural educator",
    "exdirigente de relaciones exteriores": "Former head of external relations",
    "doctor en jurisprudencia": "Doctor of law",
    "líder afrodescendiente": "Afro-descendant leader",
    "organización afro": "Afro-descendant organisation",
    "organización indígena": "Indigenous organisation",
    "publicista": "Advertising professional",
    "defensora de derechos humanos": "Human rights defender",
    "ecólogo": "Ecologist",
    "campesino/ex gobernador indígena de su comunidad": "Peasant farmer; former Indigenous governor of the community",
    "campesino/ex gobernador indígena de su comunidad (cargo tradicional)": "Peasant farmer; former Indigenous governor of the community (traditional post)",
    "campesino/comisario de la policía tradicional de su comunidad": "Peasant farmer; commissioner of the community's traditional police",
    "campesino/presidente de bienes comunales de coloradas de la virgen": "Peasant farmer; president of the communal lands of Coloradas de la Virgen",
    "campesino/ex gobernador tradicional de coloradas de la virgen": "Peasant farmer; former traditional governor of Coloradas de la Virgen",
    "campesino/ha ocupado diversos cargos como autoridad tradicional de su comunidad": "Peasant farmer; has held several posts as a traditional authority of the community",
    "campesino/segundo gobernador de jochi (cargo tradicional)": "Peasant farmer; second governor of Jochi (traditional post)",
    "empresario/ex alcalde de ahumada": "Business owner; former mayor of Ahumada",
    "empresario": "Business owner",
    "abogado/licenciado en ciencias políticas y administración pública": "Lawyer; graduate in political science and public administration",
    "abogado ambientalista": "Environmental lawyer",
    "derechos humanos": "Human rights",
    "médico": "Doctor",
    "médico pediatra": "Paediatrician",
    "agricultores/ganaderos": "Crop and livestock farmers",
    "campesino/regidor de turismo y medio ambiente del municipio de ocuilan": "Peasant farmer; councillor for tourism and environment of Ocuilan municipality",
    "ingeniera ambiental": "Environmental engineer",
    "comerciantes": "Traders",
    "activista/ex sacerdote": "Activist; former priest",
    "campesinos/apicultores": "Peasant farmers and beekeepers",
    "miembro del sistema de vigilancia comunitario de la tribu yaqui": "Member of the Yaqui tribe's community watch system",
    "encargado de los pozos de agua comunitarios": "In charge of the community water wells",
    "contador/presidente de la administración ciudadana del agua de coyotepec": "Accountant; president of Coyotepec's citizen water administration",
    "ex presidente de la administración ciudadana del agua de coyotepec": "Former president of Coyotepec's citizen water administration",
    "ecoturismo": "Ecotourism",
    "campesina/miembro del comisariado ejidal de san pedro tlanixco": "Peasant farmer; member of the ejido commission of San Pedro Tlanixco",
    "obrero": "Labourer",
    "transportista": "Haulier",
    "técnico en medioambiente": "Environmental technician",
    "productor de plátanos": "Banana grower",
    "productor de cacao": "Cocoa grower",
    "defensora ambiental": "Environmental defender",
    "investigador": "Researcher",
    "ingeniera agrícola/activista": "Agricultural engineer; activist",
    "emprendedora turística": "Tourism entrepreneur",
    "gobernador, consejero": "Governor; councillor",
    "líderesa nasa": "Nasa leader",
    "líder nasa": "Nasa leader",
    "operario de maquinaria pesada": "Heavy machinery operator",
    "auxiliar de enfermería": "Nursing assistant",
    "dirigente indígena y líder minero": "Indigenous leader and miners' leader",
    "defensor de derechos humanos y ambientalista": "Human rights defender and environmentalist",
    "guardaparque": "Park ranger",
    "ex presidente del comisariado ejidal de la comunidad de cajón de cancio": "Former president of the ejido commission of Cajón de Cancio",
    "activista/comunicador": "Activist; communicator",
    "derechos territoriales y ambientales": "Territorial and environmental rights",
    "defensa del territorio": "Defence of the territory",
    "territorios y defensa de territorio": "Territories and defence of territory",
    "parroco": "Parish priest",
    "profesor y sindicalista": "Teacher and trade unionist",
    "enfermero/representante de uno de los cuatro barrios de cherán": "Nurse; representative of one of the four neighbourhoods of Cherán",
    "tesorero de bienes comunales de cherán": "Treasurer of the communal lands of Cherán",
    "secretario de bienes comunales de cherán": "Secretary of the communal lands of Cherán",
    "pescador y agricultor": "Fisher and farmer",
    "agricultor y profesor": "Farmer and teacher",
    "lideresa": "Leader",
    "líder comunitario": "Community leader",
    "dirigente comunitario": "Community leader",
    "doctor": "Doctor",
    "gobernador electo": "Governor-elect",
    "tesorera": "Treasurer",
    "simpatizante": "Supporter",
    "secretario general": "Secretary general",
    "secrecretario general": "Secretary general",
    "ex presidente": "Former president",
    "exdirigente": "Former leader",
    "vicepresidenta": "Vice-president",
    "exvicepresidente": "Former vice-president",
    "ex consejero": "Former councillor",
    "cofundador": "Co-founder",
    "asesor": "Adviser",
    "asesor jurídico": "Legal adviser",
    "coordinador regional": "Regional coordinator",
    "dirigente de relaciones exteriores": "Head of external relations",
    "defensora de los derechos ambientales y derechos de los pueblos indígenas": "Defender of environmental rights and the rights of Indigenous peoples",
    "dirigenta de la mujer": "Women's leader",
    "representante de molleturo/ líder de san pedro de yumate": "Representative of Molleturo; leader of San Pedro de Yumate",
    "dirigente de territorio": "Leader for territory",
    "ex consejera de justicia": "Former councillor for justice",
    "ex consejera mayor": "Former senior councillor",
    "líder cafetero": "Coffee growers' leader",
    "directora": "Director",
    "coordinador del área de conservación biocultural": "Coordinator of the biocultural conservation area",
    "director del área legal": "Head of the legal department",
    "asistente dirección general": "Assistant to the general management",
    "comité": "Committee",
    "líder agrario de su comunidad": "Agrarian leader of the community",
    "coordinadora del programa de territorio, derechos humanos y desarrollo": "Coordinator of the territory, human rights and development programme",
    "responsable relaciones públicas y cooperación": "In charge of public relations and cooperation",
    "miembro fundador": "Founding member",
    "miembro del consejo comunitario": "Member of the community council",
    "presidente suplente": "Deputy president",
    "integrante y líder": "Member and leader",
    "parte de los fundadores": "One of the founders",
    "ex corregidor": "Former corregidor (local official)",
    "corregidor": "Corregidor (local official)",
    # CIMI and CPT (Portuguese)
    "liderança": "Leader", "sem - terra": "Landless worker", "sem-terra": "Landless worker", "posseiro": "Land occupant (posseiro)",
    "posseira": "Land occupant (posseiro)", "trab. rural": "Rural worker", "trabalhador rural": "Rural worker", "assentado": "Land-reform settler",
    "assentada": "Land-reform settler", "índio": "Indigenous person", "indígena (pt)": "Indigenous person", "ribeirinho": "River-dweller",
    "ribeirinha": "River-dweller", "presidente de str": "President of a rural workers' union", "ag. pastoral": "Pastoral agent",
    "agente pastoral (pt)": "Pastoral agent", "religioso": "Member of the clergy", "religiosa": "Member of the clergy",
    "dirigente sindical": "Union leader", "quilombola": "Quilombola (Afro-Brazilian community)", "aliados": "Ally", "pescador (pt)": "Fisher",
    "sindicalista": "Trade unionist", "liderança indígena": "Indigenous leader", "funcionário público": "Public servant",
    "político": "Politician", "pequeno proprietário": "Smallholder", "faxinalense": "Faxinalense (traditional communal-land community)",
    "advogado": "Lawyer", "ameaçados de morte": "Threatened with death", "ameaça de morte": "Threatened with death",
    "ameaçado de morte": "Threatened with death", "tentativas de assassinato": "Attempted murder", "assassinatos": "Murder",
    "ameaçados de prisão": "Threatened with arrest", "tentativa/ameaça exp.": "Attempted or threatened eviction",
    "perseguição política": "Political persecution", "despejos": "Evictions", "ameaça de despejo": "Threat of eviction",
    "pistolagem": "Hired gunmen", "trabalho escravo": "Slave labour", "expulsão": "Expulsion",
    "conflito em área indígena": "Conflict on Indigenous land", "conflitos pela água": "Water conflict",
    "repressão à manifestação": "Repression of a protest", "ausência de políticas públicas": "No public policy",
    "sem informação": "No information", "questão ambiental": "Environmental dispute", "manifestação": "Protest", "invasão": "Invasion",
    "conflito trabalhista": "Labour dispute", "grilagem": "Land grabbing with forged titles (grilagem)",
    "falhas da política de assentamento": "Failures of land-reform settlement policy", "superexploração": "Overexploitation of workers",
    "conflitos em área de garimpo": "Conflict in a wildcat-mining area", "destruição de roças": "Destruction of crops",
    "assentamento inadequado": "Inadequate settlement", "desrespeito trabalhista": "Labour rights violated",
    "conflito em área quilombola": "Conflict on quilombola land", "uso e preservação": "Use and preservation",
    "barragens e açudes": "Dams and reservoirs", "apropriação particular": "Private appropriation", "açudes": "Reservoirs",
    "cobrança": "Charging for water", "destruição e ou poluição": "Destruction or pollution",
    "não cumprimento de procedimentos legais": "Legal procedures not followed", "procedimentos legais": "Legal procedures not followed",
    "diminuição do acesso à água": "Less access to water", "ameaça de expropriação": "Threat of expropriation",
    "impedimento de acesso à água": "Access to water blocked", "desconstrução do histórico-cultural": "Destruction of history and culture",
    "não reassentamento": "Not resettled", "pesca predatória": "Predatory fishing", "falta de projeto de reassentamento": "No resettlement plan",
    "reassentamento inadequado": "Inadequate resettlement", "contaminação por agrotóxico": "Pesticide contamination",
    "divergência": "Dispute", "expropriação": "Expropriation",
    "assasinatos, violência contra a pessoa": "Murder; violence against the person",
    "assassinatos, violência contra a pessoa": "Murder; violence against the person",
    # CIMI's section headings and kinds of damage, put into English by hand (the model garbled them)
    "invasões possessórias, exploração ilegal de recursos naturais e danos diversos ao patrimônio": "Land invasions, illegal exploitation of natural resources and other damage to property",
    "ilegal de recursos naturais e danos diversos ao patrimônio": "Land invasions, illegal exploitation of natural resources and other damage to property",
    "desassistência na área de saúde": "Lack of health care",
    "desassistência na área da saúde": "Lack of health care",
    "desassistência geral": "General lack of assistance",
    "desassistência na área de educação escolar indígena": "Lack of Indigenous schooling",
    "desassistência na área da educação escolar indígena": "Lack of Indigenous schooling",
    "desassistência na área de educação": "Lack of schooling",
    "desassistência à produção agrícola": "Lack of support for farming",
    "conflitos relativos a direitos territoriais": "Conflicts over land rights",
    "omissão e morosidade na regularização de terras": "Omission and delay in recognising land",
    "assassinato": "Killing",
    "assassinatos de indígenas": "Killings of Indigenous people",
    "tentativa de assassinato": "Attempted killing",
    "tentativas de assassinato de indígenas no brasil": "Attempted killings of Indigenous people in Brazil",
    "ameaças várias": "Various threats",
    "e ameaça de morte": "Death threat",
    "ameaças de morte a indígenas no brasil": "Death threats against Indigenous people in Brazil",
    "morte por desassistência à saúde": "Death from lack of health care",
    "mortes por desassistência à saúde": "Deaths from lack of health care",
    "homicídio culposo": "Manslaughter",
    "homicídios culposos": "Manslaughter",
    "racismo e discriminação étnico culturais": "Racism and ethnic and cultural discrimination",
    "racismo e discriminação étnico-cultural": "Racism and ethnic and cultural discrimination",
    "racismo e discriminações étnico-culturais": "Racism and ethnic and cultural discrimination",
    "mortalidade infantil": "Infant mortality",
    "mortalidade na infância": "Child mortality",
    "mortes de crianças indígenas por desnutrição": "Deaths of Indigenous children from malnutrition",
    "desnutrição": "Malnutrition",
    "desnutrição – desassistência na área de saúde": "Malnutrition: lack of health care",
    "suicídio": "Suicide",
    "suicídios": "Suicides",
    "tentativa de suicídio": "Attempted suicide",
    "tentativas de suicídio": "Attempted suicides",
    "suicídio e tentativa de suicídio": "Suicide and attempted suicide",
    "lesões corporais": "Bodily harm",
    "lesões corporais dolosas": "Intentional bodily harm",
    "lesão corporal dolosa": "Intentional bodily harm",
    "lesões corporais sofridas por indígenas": "Bodily harm suffered by Indigenous people",
    "abuso de poder": "Abuse of power",
    "disseminação de bebida alcoólica": "Spread of alcohol",
    "disseminação de bebida alcoólica e drogas": "Spread of alcohol and drugs",
    "disseminação de bebida alcoólica e outras drogas": "Spread of alcohol and other drugs",
    "violências sexuais": "Sexual violence",
    "violência sexual": "Sexual violence",
    "violências sexuais praticadas contra indígenas no brasil": "Sexual violence against Indigenous people in Brazil",
    "violências contra o patrimônio": "Violence against property",
    "danos ambientais e biológicos": "Environmental and biological damage",
    "danos ambientais e biológicos em terras indígenas": "Environmental and biological damage on Indigenous lands",
    "violência contra povos indígenas isolados e de pouco contato": "Violence against isolated Indigenous peoples and peoples with little contact",
    "povos indígenas continuam sendo exterminados na amazônia": "Indigenous peoples are still being exterminated in the Amazon",
    "apropriação indébita – retenções de cartões bancários": "Misappropriation: bank cards withheld",
    "apropriações indébitas – retenções de cartões bancários": "Misappropriation: bank cards withheld",
    "apropriações indébitas - retenções de cartões bancários": "Misappropriation: bank cards withheld",
    "desaparecimento": "Disappearance",
    "garimpo": "Wildcat mining",
    "garimpo ilegal": "Illegal wildcat mining",
    "agrotóxico": "Pesticides",
    "poluição por agrotóxico": "Pesticide pollution",
    "soja e agrotóxico": "Soy and pesticides",
    "queimadas": "Burning of land",
    "obras do pac": "Works under the federal Growth Acceleration Programme (PAC)",
    "não regularização fundiária": "Land not regularised",
    "plantação de maconha": "Marijuana planting",
    "sumiço de bens, desvio de recursos": "Goods gone missing, funds diverted",
    "destruição do patrimônio": "Destruction of property",
    "apreensão de patrimônio indígena": "Seizure of Indigenous property",
    "reintegração de posse": "Repossession of land (eviction order)",
    "destruição de roça": "Destruction of a garden plot",
    "retirada de palmito": "Taking of palm hearts",
    "extração ilegal de castanha": "Illegal gathering of Brazil nuts",
    "arrendamento de área indígena": "Leasing of Indigenous land",
}
# Front Line Defenders' own tags in the languages of the saved pages, as its English pages word them.
FLD_TAGS = {
    "حقوق الإنسان": "Human Rights", "الفَسَاد": "Corruption", "الحُقُوقُ البِيئيّة": "Environmental Rights",
    "الحُقُوق المدنيّة والسّياسيّة": "Civil & Political Rights", "свобода выражения мнений": "Freedom of Expression",
    "حَقُّ الأرض": "Land Rights", "حُرِّيةُ التَّعبِير": "Freedom of Expression", "земельные права": "Land Rights",
    "حُقُوقُ العُمّال": "Labour Rights / Trade Union", "حُرِّيةُ التّجمُّع وتَكوِين الجَمعيّات": "Freedom of Association",
    "гражданские и политические права": "Civil & Political Rights", "права коренных народностей": "Indigenous Peoples / Campesino Rights",
    "права детей": "Children's Rights", "права человека": "Human Rights", "свобода объединений": "Freedom of Association",
    "трудовые права": "Labour Rights / Trade Union", "مشاركة المواطن": "Citizen Participation", "حقوق مجتمع المثليين": "LGBT+ Rights",
    "беженцы / внутренне перемещенные лица / мигранты": "Refugees / IDPs / Migrants", "экологические права": "Environmental Rights",
    "права женщин и гендерные права": "Gender/Women's Rights", "الجِنسَانيّة وحُقُوق المَرأةُ": "Gender/Women's Rights",
    "تَقرِيرُ المَصِير": "Self-Determination", "حُقُوقُ الشُّعوب الَأصلِيَّة": "Indigenous Peoples / Campesino Rights",
    "حُقُوقُ الأقلِّيات": "Minority Rights", "النّشاطُ السّيبراني": "Cyber Activism", "الصّحافَةُ": "Journalism",
    "حقوق السجناء و السجينات": "Prisoner Rights", "الإِفلات مِن العِقاب / العَدَالَة": "Impunity / Justice", "права лгбти": "LGBT+ Rights",
    "протесты / собрания": "Protests / Assembly", "права заключенных": "Prisoner Rights", "доступ к услугам здравоохранения": "Access to Healthcare",
    "المُضايَقةُ القَضَائِيَّة": "Judicial Harassment", "арест/задержание/тюремное заключение": "Arrest / Detention / Imprisonment",
    "الاعتِقالُ / التَّوقِيفُ / السِّجنُ": "Arrest / Detention / Imprisonment", "الاحتِجازُ التَّعسُفيّ": "Arbitrary detention",
    "судебное преследование": "Judicial Harassment", "المُداهَمَةُ / الاقتِحَامُ / السَّرقَةُ": "Raid / Break-in / Theft",
    "i̇zleme": "Surveillance", "izleme": "Surveillance", "угрозы/запугивание": "Threats / Intimidation", "yargısal taciz": "Judicial Harassment",
    "الاستِجوَابُ / التَّحقِيقُ": "Questioning / Interrogation", "الأعمال الإنتقامية": "Reprisals", "расправа": "Reprisals",
    "произвольное задержание": "Arbitrary detention", "diğer tacizler": "Other Harassment", "حَظرُ السَّفَر": "Travel Ban",
    "مُحاوَلةُ القَتلِ": "Attempted Killing", "التَّهدِيد / التَّخويِف": "Threats / Intimidation", "облава/взлом/кража": "Raid / Break-in / Theft",
    "нападение": "Physical Attack", "yakalama / gözaltı / hapis": "Arrest / Detention / Imprisonment", "عنف": "Violence",
    "الاختِفَاءُ القَسرِيّ": "Enforced Disappearance", "التَّعذِيب / سُوءُ المُعَامَلَة": "Torture / Ill-Treatment",
    "مُضايَقات أُخرَى": "Other Harassment", "الاعتِداءُ الجَسَدِي": "Physical Attack", "المُراقَبَةُ": "Surveillance", "التشهير": "Defamation",
    "حَمَلاتُ التَّشهِير": "Smear Campaign", "запрет на выезд": "Travel Ban", "насилие": "Violence", "пытки/дурное обращение": "Torture / Ill-Treatment",
    "убийство": "Killing", "misilleme": "Reprisals", "seyahat yasağı": "Travel Ban", "keyfi gözaltı": "Arbitrary detention",
    "karalama kampanyası": "Smear Campaign", "siber-saldırı": "Cyber-attack", "sorgulama": "Questioning / Interrogation",
    "fiziksel saldırı": "Physical Attack", "يواجه اتهامات": "Facing charges", "متهم": "Charged", "حظر السّفر": "Travel Ban",
}
# Group names that carried the sources' own words or our shorthand.
GROUP_WORDS = {
    "Massacre (CPT: 3 or more killed in one land-conflict event)": "Massacre: three or more people killed in one land conflict (the Pastoral Land Commission's definition)",
    'Killing (source: "Assasinatos, Violência contra a pessoa")': "Killing",
    "Other: Açudes": "Other: reservoirs", "Other: Sem Informação": "Other: no information", "Other: Cobrança": "Other: charging for water",
    "Type not read (columns not verified)": "Kind not read from the table",
    "Other (section: Povos indígenas continuam sendo exterminados na Amazônia)": "Other (section: Indigenous peoples are still being exterminated in the Amazon)",
}
CIMI_FAMILY = [
    ("Against isolated and recently contacted peoples", r"isolad|pouco contato|isolated|recently contacted"),
    ("By the state's neglect: health, schooling, help", r"omiss|desassist|sa[uú]de|suic|mortalidade|educa|lack of|neglect|malnutrition|suicide|child mortality|child deaths|alcohol"),
    ("Against their land and property", r"patrim|territor|regulariza|invas|land regularisation|territorial|invasion|property|environmental and biological|farming"),
    ("Against the person: killings, attacks, threats", r"pessoa|assassin|les[õo]es|tentativ|racismo|amea[çc]a|sexual|abuso|murder|manslaughter|threat|bodily|abuse of power|racism|disappearance|misappropriation"),
]
# CIMI's chapter headings by hand: the reports print them in mixed small
# capitals, which the model turned into nonsense.
CIMI_CHAPTER = [
    (r"omissao e morosidade", "Omission and delay in recognising land"),
    (r"^violencia por omissao", "Violence by omission of the public authorities"),
    (r"^violencias? contra o patrimonio", "Violence against property"),
    (r"^violencia contra a pessoa", "Violence against the person"),
    (r"^violencia contra povos indigenas isolados", "Violence against isolated Indigenous peoples and peoples with little contact"),
    (r"^invasoes possessorias", "Land invasions, illegal exploitation of natural resources and other damage to property"),
    (r"^conflitos relativos", "Conflicts over land rights"),
    (r"^danos ambientais", "Environmental and biological damage"),
    (r"^suicidios? ?(/|e) ?tentativas?", "Suicides and attempted suicides"), (r"^suicidio", "Suicides"),
    (r"^tentativas? de assassinato", "Attempted killings"), (r"^assassinatos?", "Killings"),
    (r"^homicidios? culposos?", "Manslaughter"), (r"^les(oes|ao) corpora", "Intentional bodily harm"),
    (r"^racismo", "Racism and ethnic and cultural discrimination"),
    (r"^violencias? sexua", "Sexual violence"),
    (r"^ameacas? de morte", "Death threats"), (r"^ameacas? varias", "Various threats"), (r"^abuso de poder", "Abuse of power"),
    (r"^apropriac(oes|ao) indebitas?", "Misappropriation: bank cards withheld"),
    (r"^desassistencia na area d[ea] saude", "Lack of health care"),
    (r"^desassistencia na area d[ea] educacao", "Lack of Indigenous schooling"), (r"^desassistencia", "Lack of assistance"),
    (r"^mortes de criancas", "Deaths of Indigenous children from malnutrition"),
    (r"^mortes? por desassistencia", "Deaths from lack of health care"), (r"^mortes por", "Deaths from lack of health care"),
    (r"^mortalidade (infantil|na infancia)", "Child mortality"),
    (r"^desnutricao", "Malnutrition and lack of health care"),
    (r"^disseminacao", "Spread of alcohol and other drugs"),
    (r"^relacao dos povos isolados", "Isolated peoples threatened with extinction"),
    (r"^povos indigenas de contato recente", "Recently contacted Indigenous peoples threatened with extinction"),
]


def cimi_chapter(v):
    m = re.match(r"cap[ií]tulo ([IVX]+) *[–-] *(.*)$", str(v).strip(), re.I)
    if not m:
        return None
    t = "".join(c for c in unicodedata.normalize("NFD", m.group(2).lower()) if not unicodedata.combining(c))
    en = next((e for rx, e in CIMI_CHAPTER if re.search(rx, t)), None)
    return f"Chapter {m.group(1).upper()}: {en}" if en else None


TEXT_FIELDS = {
    "land_of_resistance": ("es", ["defence_activity", "event_description", "violence_context", "other_types_of_violence"]),   # the place fields are names and stay as given
    "cimi_indigenous_violence": ("pt", ["description", "means_used", "type_of_damage_or_conflict", "circumstances", "motive_or_means_used", "measures_taken",
                                        "causes", "probable_causes", "probable_motives", "risk", "causes_and_circumstances", "consequences", "type_of_conflict", "type_of_conflict_and_parties", "type_of_damage",
                                        "type_of_activity", "situation", "section (as printed)", "chapter"]),
    "caci_indigenous": ("pt", ["description"]),
    "cpt_massacres": ("pt", ["description (Portuguese, as published)"]),
    "frontline_cases": (None, ["title", "status", "about the situation", "about the defender", "role", "case updates"]),
}
LABEL_FIELDS = {
    "land_of_resistance": ("es", ["name_type", "gender", "ethnic_community (yes/no)", "ethnic_community", "resource_defended", "defending_from",
                                  "type_of_violence", "case_status", "state_responsibility", "complaints_or_alerts_to_state", "occupation", "position",
                                  "information_source"]),
    "caci_indigenous": ("pt", ["types_of_violence"]),
    "cpt_violence_tables": ("pt", ["category"]),
    "cpt_threatened_2000_2011": ("pt", ["category", "type_of_violence", "situation_of_violence", "sheet title"]),
    "cpt_water_conflicts": ("pt", ["conflict_type", "conflict_situation"]),
}
# The smaller files first, so their English is made on the first run; CIMI's
# 9,202 cases last (they take several days' runs to translate).
FILES = ["gw_killings", "cpt_massacres", "caci_indigenous", "frontline_cases", "cpt_violence_tables", "cpt_threatened_2000_2011",
         "cpt_water_conflicts", "cpt_overexploitation", "cpt_slave_labour_cases", "cpt_slave_labour_by_state", "public_agencies_conflicts",
         "cpt_areas_of_conflict", "cpt_land_conflicts", "land_of_resistance", "cimi_indigenous_violence"]


def plain(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower().replace("'", "").replace("-", " ")).strip()


def runaway(out, text):
    """The model sometimes gets stuck and repeats one scrap of a word over and over."""
    return bool(re.search(r"mainstremainstre|(.{2,25}?)\1{5,}", str(out)) and not re.search(r"(.{2,25}?)\1{5,}", str(text)))


def listed(v):
    """A list the source stored as text, such as "['amenaza', 'otro']": its items, or None."""
    m = re.fullmatch(r"\s*\[(.*)\]\s*", v) if isinstance(v, str) else None
    return re.findall(r"'([^']*)'", m.group(1)) if m else None


class Translator:
    """Argos Translate, run on the build machine; every result kept in CACHE."""

    def __init__(self):
        self.cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
        self.started = time.time()
        self.ready = {}
        self.new = 0
        self.pending = 0
        self.failed = None
        self.argos = None

    def _load(self, lang):
        if lang in self.ready:
            return self.ready[lang]
        self.ready[lang] = None
        try:
            if self.argos is None:
                # Its usual sentence splitter (stanza) no longer loads with the current PyTorch; the small built-in one does.
                os.environ.setdefault("ARGOS_CHUNK_TYPE", "MINISBD")
                subprocess.run([sys.executable, "-m", "pip", "install", "-q", "argostranslate"], check=True)
                import argostranslate.package, argostranslate.translate   # noqa: E401
                argostranslate.package.update_package_index()
                self.argos = (argostranslate.package, argostranslate.translate)
            pkg, tr = self.argos
            have = {(p.from_code, p.to_code) for p in pkg.get_installed_packages()}
            if (lang, "en") not in have:
                want = next(p for p in pkg.get_available_packages() if p.from_code == lang and p.to_code == "en")
                pkg.install_from_path(want.download())
            self.ready[lang] = lambda text: tr.translate(text, lang, "en")
        except Exception as e:  # noqa: BLE001
            self.failed = f"{lang}: {type(e).__name__}: {e}"
            print(f"attacks_plain: no translation from {lang} ({e})", flush=True)
        return self.ready[lang]

    def __call__(self, text, lang):
        text = str(text or "").strip()
        if not text or not lang or lang == "en":
            return None
        key = hashlib.sha1(f"{lang}|{text}".encode("utf-8")).hexdigest()
        if key in self.cache and runaway(self.cache[key], text):
            del self.cache[key]
        if key in self.cache:
            return self.cache[key]
        if time.time() - self.started > BUDGET:
            self.pending += 1
            return None
        fn = self._load(lang)
        if not fn:
            self.pending += 1
            return None
        try:
            out = fn(text)
            if runaway(out, text):   # once more, a sentence at a time
                out = " ".join(fn(x) for x in re.split(r"(?<=[.!?;])\s+", text) if x.strip())
            if runaway(out, text):
                self.pending += 1
                return None
        except Exception as e:  # noqa: BLE001
            print(f"attacks_plain: a text from {lang} could not be translated ({e})", flush=True)
            self.pending += 1
            return None
        self.cache[key] = out
        self.new += 1
        if self.new % 200 == 0:
            self.save()
            print(f"attacks_plain: {self.new} new translations", flush=True)
        return out

    def save(self):
        OUT.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(self.cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


DICT_ONLY = {"information_source", "ethnic_community", "ethnic_community (yes/no)", "gender", "name_type"}


def label(v, lang, mt, field=""):
    s = str(v).strip()
    hit = TERMS.get(s.lower())
    if hit:
        return hit
    if field in DICT_ONLY:
        return None
    if len(s) <= 120:
        return mt(s, lang)
    return None


def excel_date(v):
    try:
        d = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=float(v))
        return d.strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return None


def tagkey(t):
    t = unicodedata.normalize("NFC", str(t)).lower()
    return re.sub(r"[\u064b-\u0652\u0670\u0640]", "", t).strip()


FLD_INDEX = {tagkey(k): v for k, v in FLD_TAGS.items()}


def fld_tags(v):
    out, unknown = [], []
    vals = v if isinstance(v, list) else [v]
    for item in vals:
        for t in re.split(r"\s*#", str(item or "")):
            t = t.strip()
            if not t:
                continue
            en = FLD_INDEX.get(tagkey(t))
            if en:
                out.append(en)
            elif re.fullmatch(r"[\x00-\x7f]+", t):
                out.append(t)
            else:
                out.append(t)
                unknown.append(t)
    return list(dict.fromkeys(out)), unknown


# Who the people in the CPT's tables were, put into English by hand (the model garbled them).
CPT_PEOPLE = {
    "(a)indígena": "Indigenous person",
    "(o)indígena": "Indigenous person",
    "índia": "Indigenous person",
    "índio": "Indigenous person",
    "indígenas": "Indigenous person",
    "advogado/a": "Lawyer",
    "advogado/ a": "Lawyer",
    "aliadas": "Ally",
    "aliado": "Ally",
    "aliado/a": "Ally",
    "atingida por barragem": "Person affected by a dam",
    "atingido por barragem": "Person affected by a dam",
    "ativista de direitos humanos": "Human rights activist",
    "caiçara": "Caiçara (traditional coastal people)",
    "camponês de fundo de pasto": "Fundo de pasto peasant (shared pasture)",
    "camponês de fundo e fecho de pasto": "Fundo and fecho de pasto peasant (shared pasture)",
    "castanheiro": "Brazil nut gatherer",
    "criança": "Child",
    "defensor público": "Public defender",
    "delegado do trabalho": "Labour ministry delegate",
    "extrativista": "Extractivist (forest gatherer)",
    "funcionária pública": "Public servant",
    "garimpeiro": "Wildcat miner (garimpeiro)",
    "geraizeira": "Geraizeiro (traditional savanna people)",
    "geraizeiro": "Geraizeiro (traditional savanna people)",
    "indigenista": "Indigenist (works with Indigenous peoples)",
    "liderança quilombola": "Quilombola leader",
    "marisqueira": "Shellfish gatherer",
    "ocupante": "Occupant",
    "palmiteiro": "Heart-of-palm gatherer",
    "pequena proprietária": "Smallholder",
    "pequeno arrendatário": "Small tenant farmer",
    "pescadora": "Fisher",
    "quebradeira de coco": "Babassu nut breaker",
    "quebradeiras de coco babaçu": "Babassu nut breaker",
    "retireira": "Retireiro (traditional floodplain herder)",
    "sem terra": "Landless worker",
    "seringueira": "Rubber tapper",
    "seringueiro": "Rubber tapper",
    "trabalhador assalariado": "Wage worker",
    "vazanteiro": "Vazanteiro (traditional riverbank farmer)",
}
CPT_SITUATION = {"conflitos pela água": "Water conflict", "conflito por terra": "Land conflict", "conflito por": "Land conflict", "conflito em área": "Conflict in an area (cut short in the table)", "saque": "Looting",
                 "conflito em área quilombola": "Conflict on quilombola land", "conflito trabalhista": "Labour dispute", "conflito em área indígena": "Conflict on Indigenous land"}
# The Pastoral Land Commission's land-conflict tables: every value of the word columns.
CPT_LAND = {
    "assentados": "Land-reform settlers",
    "assentado": "Land-reform settlers",
    "capataz, gerente ou administrador da fazenda": "Farm foreman, manager or administrator",
    "comerciante": "Trader",
    "empresário": "Businessperson or company",
    "empresário internacional": "Foreign businessperson or company",
    "fazendeiro": "Rancher or large farmer",
    "força nacional de segurança": "National Public Security Force",
    "funcionário público": "Public servant",
    "garimpeiro": "Wildcat miner (garimpeiro)",
    "governo estadual": "State government",
    "governo federal": "Federal government",
    "governo municipal": "Municipal government",
    "grande arrendatário": "Large tenant farmer",
    "grileiro": "Land grabber (grileiro)",
    "hidrelétrica": "Hydroelectric company",
    "igreja": "Church",
    "judiciário": "Courts",
    "madeireiro": "Logger",
    "militar do exército": "Army soldier",
    "milícia privada": "Private militia",
    "mineradora": "Mining company",
    "mineradora internacional": "Foreign mining company",
    "ministério da marinha": "Ministry of the Navy",
    "ocupante": "Occupant",
    "outros": "Others",
    "pequenos proprietários": "Smallholders",
    "pequeno proprietário": "Smallholders",
    "pescadores": "Fishers",
    "pescador": "Fishers",
    "pistoleiro": "Hired gunman",
    "policial civil": "Civil police officer",
    "policial militar": "Military police officer",
    "posseiros": "Land occupants (posseiros)",
    "posseiro": "Land occupants (posseiros)",
    "presidente de cooperativa": "Head of a cooperative",
    "segurança privada": "Private security",
    "sem informação": "No information",
    "traficante": "Drug trafficker",
    "índio": "Indigenous person",
    "agente pastoral": "Pastoral agent",
    "aliados": "Allies",
    "ambientalista": "Environmentalist",
    "atingido por barragem": "People affected by dams",
    "atingidos por barragens": "People affected by dams",
    "ativista de direitos humanos": "Human rights activist",
    "caiçara": "Caiçaras (traditional coastal people)",
    "camponeses de fecho de pasto": "Fecho de pasto peasants (shared pasture)",
    "camponeses de fundo de pasto": "Fundo de pasto peasants (shared pasture)",
    "camponês de fundo e fecho de pasto": "Fundo and fecho de pasto peasants (shared pasture)",
    "extrativista": "Extractivists (forest gatherers)",
    "extrativistas": "Extractivists (forest gatherers)",
    "faxinalenses": "Faxinalenses (traditional communal-land communities)",
    "geraizeiro": "Geraizeiros (traditional savanna people)",
    "indígenas": "Indigenous people",
    "liderança": "Leader",
    "liderança indígena": "Indigenous leader",
    "quebradeiras de coco babaçu": "Babassu nut breakers",
    "quilombola": "Quilombolas (Afro-Brazilian communities)",
    "quilombolas": "Quilombolas (Afro-Brazilian communities)",
    "retireiros": "Retireiros (traditional floodplain herders)",
    "ribeirinho": "River-dwellers",
    "ribeirinhos": "River-dwellers",
    "sem terra": "Landless workers",
    "seringueiro": "Rubber tappers",
    "seringueiros": "Rubber tappers",
    "sindicalista": "Trade unionist",
    "trabalhador rural": "Rural worker",
    "vazanteiros": "Vazanteiros (traditional riverbank farmers)",
    "advogado": "Lawyer",
    "político": "Politician",
    "aquisição": "Being purchased",
    "arrecadação": "Being taken into public ownership",
    "assentamento": "Land-reform settlement",
    "certificada": "Certified",
    "declarada": "Declared",
    "delimitada": "Delimited",
    "demarcada": "Demarcated",
    "desapropriada": "Expropriated",
    "desapropriação suspensa": "Expropriation suspended",
    "em desapropriação": "Being expropriated",
    "em estudo": "Under study",
    "em fase de reconhecimento": "In the process of recognition",
    "grilada": "Taken with forged titles",
    "homologada": "Ratified",
    "indefinida": "Undefined",
    "indenização": "Compensation",
    "litígio": "In dispute",
    "nenhuma": "None",
    "não desapropriável": "Cannot be expropriated",
    "reconhecida": "Recognised",
    "sem vistoria": "Not inspected",
    "termo de autorização de uso": "Permit to use the land",
    "titulada": "Titled",
    "vistoriada": "Inspected",
    "área titulada": "Titled",
    "devoluta": "Unallocated public land (devoluta)",
    "devoluta grilada": "Unallocated public land taken with forged titles",
    "particular": "Private",
    "particular/pública": "Private and public",
    "propriedade coletiva": "Collective property",
    "propriedade estatal": "State property",
    "pública": "Public",
    "pública/grilada": "Public land taken with forged titles",
    "área de proteção ambiental": "Environmental protection area",
    "área de assentamento": "Land-reform settlement",
    "área de posse": "Occupied without title (posse)",
    "área indígena": "Indigenous land",
    "área quilombola": "Quilombola land",
    "aborto": "Miscarriage",
    "agressão": "Assault",
    "ameaça de expropriação": "Threat of expropriation",
    "ameaça de morte": "Death threat",
    "ameaça de prisão": "Threat of arrest",
    "assassinato": "Murder",
    "contaminação por agrotóxico": "Pesticide contamination",
    "contaminação por minérios": "Contamination by mining",
    "criminalização": "Criminalisation",
    "cárcere privado": "Held captive",
    "danos": "Damage",
    "detenção": "Detention",
    "estupro": "Rape",
    "ferimento": "Injury",
    "grilagem": "Land grabbing with forged titles (grilagem)",
    "humilhação": "Humiliation",
    "impedimento de ir e vir": "Blocked from moving freely",
    "impedimento do exercício profissional": "Prevented from doing their job",
    "intimidação": "Intimidation",
    "morte em conseqüência": "Death as a consequence",
    "omissão/conivência": "Neglect or complicity by the authorities",
    "prisão": "Arrest",
    "subordinação por dívida": "Debt bondage",
    "tentativa de assassinato": "Attempted murder",
    "terrorismo": "Terrorism",
    "tortura": "Torture",
}
CPT_LAND_FIELDS = ("property_type", "legal_situation", "category_that_suffered_action", "category_that_caused_action", "type_of_violence")


def tidy(name, feats, mt, report):
    lang_text, text_fields = TEXT_FIELDS.get(name, (None, []))
    lang_label, label_fields = LABEL_FIELDS.get(name, (None, []))
    for f in feats:
        p = f["properties"]
        new = {}
        lang = lang_text
        if name == "frontline_cases":
            m = re.match(r"https?://[^/]+/([a-z]{2})/", str(p.get("url") or ""))
            lang = m.group(1) if m else "en"
            # Most of the Arabic, Russian and Turkish pages carry their titles and
            # text in English: words in the Latin alphabet there are left as they are.
            if lang in ("ar", "ru", "fa") and not re.search(r"[\u0400-\u04ff\u0600-\u06ff]", str(p.get("title") or "")):
                lang = "en"
        for k, v in p.items():
            if v is None or v == "":
                new[k] = v
                continue
            # Brazil's states by name, the code kept.
            if k in ("state", "state (from heading)", "state_code") and isinstance(v, str) and v.upper() in STATES and name.startswith(("cpt_", "cimi", "public_")):
                new[k] = STATES[v.upper()]
                new[f"{k} (code)"] = v
                continue
            if name == "land_of_resistance" and k == "record_created_at (Excel serial date, as given)":
                new["added to the database on"] = excel_date(v) or v
                continue
            if name == "land_of_resistance" and k == "country_code":
                new["country"] = COUNTRIES.get(str(v).upper(), v)
                new["country code"] = v
                continue
            if name == "frontline_cases" and k in ("rights", "violations"):
                en, unknown = fld_tags(v)
                new[k] = "; ".join(en)
                if v != en:
                    new[f"{k} (as tagged on the page)"] = v if isinstance(v, str) else "; ".join(map(str, v))
                for u in unknown:
                    report["frontline tags not in the table"][u] = report["frontline tags not in the table"].get(u, 0) + 1
                continue
            if name in ("cpt_violence_tables", "cpt_threatened_2000_2011"):
                hand = {"category": CPT_PEOPLE, "situation_of_violence": CPT_SITUATION}.get(k, {}).get(str(v).strip().lower())
                if hand:
                    new[k] = hand
                    new[f"{k} (as given, Portuguese)"] = v
                    continue
            if name == "cpt_land_conflicts" and k in CPT_LAND_FIELDS and str(v).lower() in CPT_LAND:
                new[k] = CPT_LAND[str(v).lower()]
                new[f"{k} (as given, Portuguese)"] = v
                continue
            if k in label_fields and isinstance(v, str):
                en = label(v, lang_label, mt, k)
                if en and en != v:
                    new[k] = en
                    new[f"{k} (as given, {LANG_NAME.get(lang_label, lang_label)})"] = v
                else:
                    new[k] = v
                continue
            if k in text_fields and isinstance(v, (str, list)) and lang and lang != "en":
                items = listed(v)
                if items is not None and all(x.lower() in TERMS for x in items):
                    new[k] = "; ".join(TERMS[x.lower()] for x in items) or None
                    if items:
                        new[f"{k} (as published, {LANG_NAME.get(lang, lang)})"] = v
                    continue
                text = v if isinstance(v, str) else "; ".join(map(str, v))
                if k == "description (Portuguese, as published)":
                    en = mt(text, lang)
                    new["description"] = en if en else "(English translation not made yet: the Portuguese is below)"
                    new[k] = v
                    continue
                if k == "chapter" and name == "cimi_indigenous_violence" and cimi_chapter(text):
                    new[k] = cimi_chapter(text)
                    new[f"{k} (as published, {LANG_NAME.get(lang, lang)})"] = v
                    continue
                en = mt(text, lang) if len(text) > 120 or not TERMS.get(text.lower()) else TERMS.get(text.lower())
                if en:
                    new[k] = en
                    new[f"{k} (as published, {LANG_NAME.get(lang, lang)})"] = v
                else:
                    new[k] = v
                    new[f"{k}: English"] = "not made yet"
                continue
            new[k] = v
        if new.get("group") in GROUP_WORDS:
            new["group (as first read)"] = new["group"]
            new["group"] = GROUP_WORDS[new["group"]]
        if name == "cimi_indigenous_violence":
            basis = f"{p.get('chapter') or ''} {p.get('section (as printed)') or ''}"
            # Delay in recognising land is printed under Chapter I, violence
            # against land and property, though its words say "omission".
            fam = "Against their land and property" if re.search(r"regulariza", plain(basis) + " " + str(p.get("group") or "").lower()) else None
            fam = fam or next((t for t, rx in CIMI_FAMILY if re.search(rx, plain(basis))), None)
            if not fam:
                fam = next((t for t, rx in CIMI_FAMILY if re.search(rx, str(p.get("group") or "").lower())), "Other")
            new["family of violence"] = fam
        if name == "frontline_cases" and lang != "en":
            new["language of the saved page"] = LANG_NAME.get(lang, lang)
        f["properties"] = new
    return feats


# ---- the CPT's areas in conflict as municipal shapes ---------------------------
def ring_bbox(ring):
    xs = [c[0] for c in ring]
    ys = [c[1] for c in ring]
    return min(xs), min(ys), max(xs), max(ys)


def inside(pt, poly):
    x, y = pt
    hit = False
    for ring in poly:
        n = len(ring)
        j = n - 1
        for i in range(n):
            xi, yi = ring[i][0], ring[i][1]
            xj, yj = ring[j][0], ring[j][1]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
                hit = not hit
            j = i
    return hit


def polys(geom):
    return [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]


def simplify(ring, tol):
    """Douglas-Peucker, keeping the ring closed and at least four points."""
    if len(ring) < 8:
        return ring
    keep = [False] * len(ring)
    keep[0] = keep[-1] = True
    # A closed ring starts and ends on one point: split it first at the point
    # farthest from there.
    far_i = max(range(len(ring)), key=lambda i: math.hypot(ring[i][0] - ring[0][0], ring[i][1] - ring[0][1]))
    keep[far_i] = True
    stack = [(0, far_i), (far_i, len(ring) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = ring[a][0], ring[a][1]
        bx, by = ring[b][0], ring[b][1]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1e-12
        far, at = 0.0, None
        for i in range(a + 1, b):
            d = abs(dy * ring[i][0] - dx * ring[i][1] + bx * ay - by * ax) / L
            if d > far:
                far, at = d, i
        if at is not None and far > tol:
            keep[at] = True
            stack += [(a, at), (at, b)]
    out = [c for c, k in zip(ring, keep) if k]
    return out if len(out) >= 4 else ring


def rounded(geom, d=4, tol=0.006):
    """Coordinates to four places, outlines simplified to about 600 m: the
    shape is for shading the municipality, not for its exact border."""
    def r(ring):
        return [[round(c[0], d), round(c[1], d)] for c in simplify(ring, tol)]
    if geom["type"] == "Polygon":
        return {"type": "Polygon", "coordinates": [r(ring) for ring in geom["coordinates"]]}
    return {"type": "MultiPolygon", "coordinates": [[r(ring) for ring in poly] for poly in geom["coordinates"]]}


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r:
        return json.loads(r.read())


def number(v):
    m = re.search(r"[\d.,]+", str(v or ""))
    if not m:
        return None
    s = m.group(0)
    # Brazilian tables write thousands with a dot.
    s = s.replace(".", "").replace(",", ".") if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s) or "," in s else s
    try:
        return float(s)
    except ValueError:
        return None


def municipal_areas(feats, report):
    muni = get_json(CGAZ + "BRA2.geojson")["features"]
    states = get_json(CGAZ + "BRA.geojson")["features"]
    by_name = {}
    for i, m in enumerate(muni):
        by_name.setdefault(plain(m["properties"].get("shapeName")), []).append(i)
        m["_bb"] = [ring_bbox(poly[0]) for poly in polys(m["geometry"])]
    state_shape = {plain(s["properties"].get("shapeName")): s for s in states}

    def contains(i, pt):
        for bb, poly in zip(muni[i]["_bb"], polys(muni[i]["geometry"])):
            if bb[0] <= pt[0] <= bb[2] and bb[1] <= pt[1] <= bb[3] and inside(pt, poly):
                return True
        return False

    def nearest(cands, pt):
        best, bd = None, 1e9
        for i in cands:
            for bb in muni[i]["_bb"]:
                cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
                d = math.hypot(cx - pt[0], cy - pt[1])
                if d < bd:
                    best, bd = i, d
        return best, bd

    groups, how = {}, {"by name and position": 0, "by name, nearest of its namesakes": 0, "by position only": 0, "state only": 0, "not placed": 0}
    for f in feats:
        p = f["properties"]
        pt = (f.get("geometry") or {}).get("coordinates")
        town = p.get("municipality")
        year = p.get("year")
        state_name = p.get("state") or ""
        key = None
        if town:
            cands = by_name.get(plain(town), [])
            # A row that names several towns, or spells one its own way: the
            # town its point was given.
            at = re.match(r"the point of (.+?) municipality", str(p.get("placed at") or ""))
            if not cands and at:
                cands = by_name.get(plain(at.group(1)), [])
            inner = [i for i in cands if pt and contains(i, pt)]
            if inner:
                key, how_ = ("m", inner[0]), "by name and position"
            elif cands and pt:
                i, d = nearest(cands, pt)
                if d < 3:
                    key, how_ = ("m", i), "by name, nearest of its namesakes"
            if key is None and pt:
                bbox_hits = [i for i in range(len(muni)) if contains(i, pt)] if not cands else []
                if bbox_hits:
                    key, how_ = ("m", bbox_hits[0]), "by position only"
        if key is None:
            s = state_shape.get(plain(state_name))
            if s is not None:
                key, how_ = ("s", plain(state_name)), "state only"
            else:
                how["not placed"] += 1
                report["areas not placed"].append(p.get("name"))
                continue
        how[how_] += 1
        g = groups.setdefault((key, year), {"rows": [], "how": set()})
        g["rows"].append(p)
        g["how"].add(how_)
    out = []
    for (key, year), g in groups.items():
        rows = g["rows"]
        if key[0] == "m":
            shape = muni[key[1]]
            town = shape["properties"].get("shapeName")
        else:
            shape = state_shape[key[1]]
            town = None
        state = rows[0].get("state") or ""
        fam = [number(r.get("families")) for r in rows]
        ha = [number(r.get("area")) for r in rows]
        listed = []
        for r in rows:
            bits = [str(r.get("conflict_name") or r.get("name") or "")]
            if r.get("families"):
                bits.append(f"{r['families']} families")
            if r.get("area"):
                bits.append(f"{r['area']} ha")
            listed.append(", ".join(b for b in bits if b))
        props = {
            "name": f"{town}, {state}" if town else f"{state} (no town named)",
            "municipality": town or "", "state": state, "year": year,
            "areas in conflict": len(rows),
            "families (sum of the figures given)": int(sum(x for x in fam if x)) if any(fam) else None,
            "hectares (sum of the figures given)": round(sum(x for x in ha if x), 1) if any(ha) else None,
            "areas in conflict, listed": "; ".join(listed),
            "drawn as": ("the municipality's area (geoBoundaries CGAZ), matched " + " and ".join(sorted(g["how"]))) if town
                        else "the whole state: these rows name no town",
            "rows match the printed state subtotals": "; ".join(sorted({str(r.get("check against printed subtotal")) for r in rows if r.get("check against printed subtotal")}))[:600],
            "group": "Areas in conflict in a municipality" if town else "Areas in conflict in a state, no town named",
            "source": "Comissão Pastoral da Terra (CPT), Conflitos no Campo, Áreas em Conflito, read from its yearly tables; municipal boundaries geoBoundaries CGAZ (CC BY 4.0)",
        }
        out.append({"type": "Feature", "geometry": rounded(shape["geometry"]), "properties": props})
    out.sort(key=lambda f: (str(f["properties"]["year"]), f["properties"]["name"]))
    report["areas matched"] = how
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mt = Translator()
    report = {"built": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "files": {}, "frontline tags not in the table": {}, "areas not placed": []}
    areas_src = None
    for name in FILES:
        src = SRC / f"{name}.geojson"
        if not src.exists():
            report["files"][name] = "not there"
            continue
        d = json.loads(src.read_text(encoding="utf-8"))
        feats = d.get("features") or []
        n = len(feats)
        if name == "cpt_areas_of_conflict":
            areas_src = json.loads(json.dumps(feats))
        tidy(name, feats, mt, report)
        d["features"] = feats
        (OUT / f"{name}.geojson").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        report["files"][name] = n
        print(f"attacks_plain: {name}: {n} records", flush=True)
    mt.save()
    if areas_src:
        tidy("cpt_areas_of_conflict", areas_src, mt, report)
        try:
            shapes = municipal_areas(areas_src, report)
            (OUT / "cpt_areas_municipal.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": shapes}, ensure_ascii=False,
                                                                       separators=(",", ":")), encoding="utf-8")
            report["files"]["cpt_areas_municipal"] = len(shapes)
            print(f"attacks_plain: areas in conflict as {len(shapes)} municipal shapes", flush=True)
        except Exception as e:  # noqa: BLE001
            report["areas"] = f"not drawn as shapes: {type(e).__name__}: {e}"
            print(f"attacks_plain: areas as shapes failed ({e})", flush=True)
    report["translations"] = {"kept": len(mt.cache), "made this run": mt.new, "not made yet (time budget or no model)": mt.pending,
                              "engine": "Argos Translate and, for 739 Land of Resistance texts, OPUS-MT with corrections (both open-source)", "trouble": mt.failed}
    (OUT / "build.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"attacks_plain: {mt.new} translated this run, {mt.pending} left for later runs", flush=True)


if __name__ == "__main__":
    main()
