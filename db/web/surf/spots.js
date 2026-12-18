/* Surf spots of India and Sri Lanka.
   Positions for the Sri Lanka spots tagged sport=surfing come from OpenStreetMap; the rest are hand-placed and approximate.
   face  = compass bearing the beach looks out to sea (offshore wind blows FROM face+180)
   swell = swell direction (coming from) that lights the spot up
   tide  = low | mid | high | all     level = beginner | intermediate | advanced
   season keys index SEASONS below. */
const SEASONS = {
  WI:  {label:'India west coast', m:[1,1,1,2,2,1,1,1,2,2,2,1], why:'Pre-monsoon (Apr to May) and post-monsoon (Sep to Nov) bring clean groundswell. June to August is the monsoon: big, stormy and for experienced surfers only.'},
  EI:  {label:'India east coast', m:[0,0,1,2,2,2,2,2,1,1,0,0], why:'Southerly swells from the Southern Ocean arrive March to September. The northeast monsoon (Oct to Dec) brings cyclones and short, choppy wind swell.'},
  AN:  {label:'Andaman Islands',  m:[1,1,2,2,1,1,1,1,1,2,2,1], why:'March to April and October to November sit between the monsoons, with clean swell and lighter winds.'},
  SLS: {label:'Sri Lanka south and west', m:[2,2,2,2,1,0,0,0,0,1,2,2], why:'The northeast monsoon makes the south and west coast offshore from November to April. From May the southwest monsoon blows it out.'},
  SLE: {label:'Sri Lanka east coast', m:[0,0,1,1,2,2,2,2,2,1,0,0], why:'When the southwest monsoon hits the other side of the island (May to October), the wind on the east coast blows offshore and the points wrap long rights.'}
};

const SPOTS = [
 // name, region, country, lat, lon, face, swell, type, level, tide, season, note
 // ── Maharashtra
 ['Kashid','Maharashtra','India',18.437,72.897,265,240,'beach','beginner','mid','WI','Long white-sand beach, gentle peaks. A Mumbai weekend favourite.'],
 ['Varsoli, Alibaug','Maharashtra','India',18.652,72.862,265,240,'beach','beginner','mid','WI','Mellow beach break close to Mumbai. Best on a small, clean swell.'],
 ['Diveagar','Maharashtra','India',18.170,72.990,262,240,'beach','beginner','mid','WI','Quiet, wide beach with soft peaks and almost nobody out.'],
 ['Ganpatipule','Maharashtra','India',17.146,73.265,262,235,'beach','intermediate','mid','WI','Punchy shore break in front of the temple. Watch the currents.'],
 ['Tarkarli and Devbagh','Maharashtra','India',16.012,73.468,262,235,'beach','beginner','mid','WI','River-mouth sandbars around Devbagh spit. Surf schools run here.'],
 // ── Goa
 ['Arambol','Goa','India',15.687,73.704,262,240,'beach','beginner','mid','WI','North Goa beginner hub with surf schools and soft rollers.'],
 ['Ashwem','Goa','India',15.648,73.715,262,240,'beach','beginner','mid','WI','Uncrowded sand and gentle peaks between Mandrem and Morjim.'],
 ['Morjim','Goa','India',15.623,73.727,262,240,'beach','beginner','mid','WI','Long beach with a river mouth at the south end that shapes the banks.'],
 ['Vagator','Goa','India',15.598,73.737,262,240,'reef','intermediate','high','WI','Rocky headland peaks. Works best on bigger swells and higher tides.'],
 ['Anjuna','Goa','India',15.577,73.739,262,240,'reef','intermediate','mid','WI','Rock-and-sand reef in front of the flea market. Mostly post-monsoon.'],
 ['Agonda','Goa','India',15.043,73.986,255,235,'beach','beginner','mid','WI','Sheltered crescent beach. Small, friendly and turtle-nesting territory.'],
 ['Palolem','Goa','India',15.009,74.023,250,235,'beach','beginner','low','WI','Calm bay that only breaks on solid swells. Good for a first paddle.'],
 // ── Karnataka
 ['Devbagh, Karwar','Karnataka','India',14.812,74.105,258,240,'beach','beginner','mid','WI','Sandbars at the Kali river mouth with the Sahyadris behind.'],
 ['Kudle Beach, Gokarna','Karnataka','India',14.528,74.313,260,240,'beach','beginner','mid','WI','Small cove with a beginner-friendly break. Surf shacks in season.'],
 ['Om Beach, Gokarna','Karnataka','India',14.519,74.317,250,235,'beach','intermediate','mid','WI','Two linked bays. The southern bay picks up more swell.'],
 ['Murudeshwar','Karnataka','India',14.094,74.484,265,240,'beach','beginner','mid','WI','Beach break beside the giant Shiva statue. Small and playful.'],
 ['Malpe','Karnataka','India',13.351,74.700,265,240,'beach','beginner','mid','WI','Udupi city beach with a surf school and soft whitewater.'],
 ['Kaup Lighthouse','Karnataka','India',13.222,74.745,265,240,'reef','intermediate','mid','WI','Rocks around the lighthouse create shifting peaks on bigger days.'],
 ['Padubidri','Karnataka','India',13.140,74.770,265,240,'beach','beginner','mid','WI','Blue Flag beach with uncrowded peaks.'],
 ['Sasihithlu, Mulki','Karnataka','India',13.075,74.785,262,240,'rivermouth','intermediate','mid','WI','Where the Shambhavi meets the sea. India\'s best-known surf town, home of Mantra Surf Club and national contests.'],
 ['Tannirbhavi, Mangaluru','Karnataka','India',12.893,74.818,265,240,'beach','beginner','mid','WI','City beach break with lifeguards. A good learner wave.'],
 ['Someshwar and Ullal','Karnataka','India',12.790,74.852,262,240,'reef','intermediate','mid','WI','Rock outcrops south of Mangaluru with punchy peaks.'],
 // ── Kerala
 ['Bekal','Kerala','India',12.391,75.032,255,240,'beach','beginner','mid','WI','Beach break below the old fort.'],
 ['Thottada and Kizhunna, Kannur','Kerala','India',11.832,75.415,245,235,'beach','beginner','mid','WI','Kerala\'s surf-camp coast. Several peaks between laterite cliffs.'],
 ['Muzhappilangad','Kerala','India',11.799,75.448,245,235,'beach','beginner','low','WI','Drive-in beach with a flat, forgiving shore. Best on small swell.'],
 ['Kappad, Kozhikode','Kerala','India',11.384,75.722,245,235,'beach','beginner','mid','WI','Historic beach with rocky ends that shape the peaks.'],
 ['Cherai','Kerala','India',10.141,76.178,260,240,'beach','beginner','mid','WI','Long beach near Kochi with consistent small waves.'],
 ['Varkala, Papanasam','Kerala','India',8.735,76.704,255,235,'beach','intermediate','mid','WI','Below the red cliffs. A fun, often punchy beach break.'],
 ['Edava and Kappil','Kerala','India',8.770,76.690,255,235,'beach','intermediate','mid','WI','North of Varkala: quieter peaks with a backwater lagoon behind.'],
 ['Kovalam, Lighthouse Beach','Kerala','India',8.383,76.978,230,220,'reef','beginner','mid','WI','Kerala\'s original surf spot. A sheltered bay with a left off the rocks.'],
 ['Samudra, Kovalam','Kerala','India',8.397,76.967,235,220,'beach','intermediate','mid','WI','North of the headland. More open and more powerful.'],
 ['Poovar','Kerala','India',8.312,77.072,215,210,'rivermouth','intermediate','mid','WI','Golden sand spit at the Neyyar mouth.'],
 // ── Tamil Nadu and Puducherry
 ['Manapad','Tamil Nadu','India',8.377,78.065,125,170,'point','advanced','mid','EI','A long right-hand point under the church headland. One of India\'s few real point breaks.'],
 ['Serenity Beach, Puducherry','Puducherry','India',11.970,79.842,95,150,'beach','beginner','mid','EI','Pondy\'s surf beach with groynes that hold the sand.'],
 ['Mahabalipuram','Tamil Nadu','India',12.616,80.199,90,150,'reef','intermediate','mid','EI','A reef near the Shore Temple and a fishing-village right.'],
 ['Kovalam Point, Covelong','Tamil Nadu','India',12.788,80.254,95,150,'point','intermediate','mid','EI','Rights off the old fort point. Home of the Covelong Classic.'],
 ['Muttukadu Reef','Tamil Nadu','India',12.820,80.249,95,150,'reef','intermediate','high','EI','Shallow reef peaks near the backwater. Best near high tide.'],
 ['Thiruvanmiyur, Chennai','Tamil Nadu','India',12.983,80.266,90,150,'beach','beginner','mid','EI','City beach break where Chennai learns to surf.'],
 // ── Andhra Pradesh and Odisha
 ['Yarada','Andhra Pradesh','India',17.656,83.272,155,180,'beach','intermediate','mid','EI','A hidden cove under the Dolphin\'s Nose headland.'],
 ['Rushikonda','Andhra Pradesh','India',17.782,83.385,120,165,'beach','beginner','mid','EI','Vizag\'s surf hub with a surf school and soft peaks.'],
 ['Bheemunipatnam','Andhra Pradesh','India',17.889,83.452,120,165,'rivermouth','intermediate','mid','EI','The Gosthani river mouth shapes the banks.'],
 ['Gopalpur-on-Sea','Odisha','India',19.262,84.913,135,170,'beach','intermediate','mid','EI','A powerful beach break facing open Bay of Bengal swell.'],
 ['Puri','Odisha','India',19.795,85.825,150,180,'beach','beginner','mid','EI','Temple-town beach where Odisha\'s surf scene started.'],
 ['Ramachandi','Odisha','India',19.862,85.990,150,180,'rivermouth','intermediate','mid','EI','The Kushabhadra river mouth on the Konark road.'],
 // ── Andaman Islands
 ['Butler Bay, Little Andaman','Andaman and Nicobar','India',10.692,92.570,95,150,'reef','intermediate','mid','AN','A long curve of beach with reef peaks. Remote, warm and empty.'],
 ['Kumari Point, Little Andaman','Andaman and Nicobar','India',10.540,92.555,140,180,'point','advanced','mid','AN','A remote right-hand reef point for experienced surfers. Bring everything.'],
 ['Jahaji Beach, Rutland','Andaman and Nicobar','India',11.420,92.616,150,180,'reef','advanced','mid','AN','Exposed reef pass. Boat access only.'],
 // ── Sri Lanka west and south
 ['Hikkaduwa North Jetty','Galle','Sri Lanka',6.143,80.096,250,240,'reef','intermediate','mid','SLS','A left and right off the harbour wall.'],
 ['Hikkaduwa Main Reef','Galle','Sri Lanka',6.137,80.098,250,235,'reef','intermediate','mid','SLS','Sri Lanka\'s classic: an A-frame reef in front of the strip, with a sea turtle or two.'],
 ['Benny\'s, Hikkaduwa','Galle','Sri Lanka',6.131,80.102,245,230,'reef','advanced','high','SLS','A heavy, shallow left on the reef. Experts only.'],
 ['Narigama','Galle','Sri Lanka',6.1196,80.1136,245,230,'beach','beginner','mid','SLS','Sand-bottom peaks south of town. Lots of surf schools.'],
 ['Dewata, Galle','Galle','Sri Lanka',6.035,80.236,210,215,'beach','beginner','mid','SLS','A sheltered bay near the fort. Beginner rollers.'],
 ['Koggala','Galle','Sri Lanka',5.9801,80.3372,190,205,'reef','intermediate','mid','SLS','A reef in front of the stilt-fishermen stretch.'],
 ['Momo\'s, Kabalana','Galle','Sri Lanka',5.9761,80.3479,190,205,'beach','beginner','mid','SLS','A friendly beach peak at Ahangama.'],
 ['The Rock, Kabalana','Galle','Sri Lanka',5.9718,80.3555,190,210,'reef','advanced','mid','SLS','A powerful peak breaking around the rock in the bay.'],
 ['The Cove, Ahangama','Galle','Sri Lanka',5.9678,80.3695,190,205,'reef','intermediate','mid','SLS','A reef peak in a small bay with a café on the sand.'],
 ['Lazy Left, Midigama','Matara','Sri Lanka',5.9620,80.3880,185,205,'reef','intermediate','mid','SLS','Long, easy-going lefts over reef. A Midigama institution.'],
 ['Ram\'s Right, Midigama','Matara','Sri Lanka',5.9608,80.3925,185,205,'reef','advanced','mid','SLS','A fast, hollow right over shallow reef.'],
 ['Plantations, Midigama','Matara','Sri Lanka',5.9597,80.3994,185,205,'reef','intermediate','mid','SLS','A right-hand reef in front of the coconut plantation.'],
 ['Jungle Beach, Midigama','Matara','Sri Lanka',5.9569,80.4127,185,205,'reef','intermediate','mid','SLS','A reef peak tucked under palms.'],
 ['Fishermen\'s Bay','Matara','Sri Lanka',5.9599,80.4237,180,205,'reef','intermediate','mid','SLS','A left and right reef at the edge of Weligama Bay.'],
 ['Weligama Bay','Matara','Sri Lanka',5.9715,80.4400,175,200,'beach','beginner','all','SLS','The island\'s biggest beginner classroom: a long sandy bay with soft rollers.'],
 ['Mirissa','Matara','Sri Lanka',5.9446,80.4581,180,200,'reef','intermediate','mid','SLS','A right-hand reef at the west end of the bay.'],
 ['Thalaramba','Matara','Sri Lanka',5.9364,80.4761,185,205,'reef','intermediate','mid','SLS','A quieter reef between Mirissa and Matara.'],
 ['Madiha','Matara','Sri Lanka',5.9360,80.5093,185,205,'reef','advanced','high','SLS','A left-hand reef with plenty of power.'],
 ['Polhena','Matara','Sri Lanka',5.9350,80.5280,180,200,'reef','beginner','high','SLS','A reef-protected lagoon with a small outer break.'],
 ['Weddawata','Matara','Sri Lanka',5.9381,80.5678,180,200,'reef','intermediate','mid','SLS','A local reef east of Matara town.'],
 ['Wellamadama','Matara','Sri Lanka',5.9349,80.5753,180,200,'beach','beginner','mid','SLS','Beach peaks near Dondra, rarely crowded.'],
 ['Hiriketiya','Matara','Sri Lanka',5.9640,80.7082,165,195,'beach','beginner','all','SLS','A horseshoe bay with a beach break on one side and a left reef on the other. The south\'s coolest little cove.'],
 ['Unakuruwa','Hambantota','Sri Lanka',6.0043,80.7671,160,195,'reef','intermediate','mid','SLS','A quiet reef near Tangalle.'],
 // ── Sri Lanka east
 ['Komari','Ampara','Sri Lanka',6.980,81.862,90,140,'beach','beginner','mid','SLE','A long, empty beach north of Pottuvil.'],
 ['Whisky Point','Ampara','Sri Lanka',6.9051,81.8452,95,150,'point','beginner','mid','SLE','A mellow right point. The east coast\'s best learner wave.'],
 ['Pottuvil Point','Ampara','Sri Lanka',6.8917,81.8450,95,160,'point','intermediate','mid','SLE','Long, sand-bottom rights running past the boulders.'],
 ['Coconut Beach','Ampara','Sri Lanka',6.8830,81.8448,95,150,'beach','beginner','mid','SLE','A soft beach peak north of the bay.'],
 ['Arugam Bay Main Point','Ampara','Sri Lanka',6.8400,81.8370,100,160,'point','intermediate','mid','SLE','A world-famous right point that peels for hundreds of metres. On contest days the whole bay is out.'],
 ['Baby Point','Ampara','Sri Lanka',6.8385,81.8355,100,160,'point','beginner','mid','SLE','The inside of Main Point: soft and forgiving.'],
 ['Elephant Rock','Ampara','Sri Lanka',6.8205,81.8310,110,165,'point','intermediate','mid','SLE','A right under the rock. Walk in through elephant country.'],
 ['Crocodile Rock','Ampara','Sri Lanka',6.8020,81.8250,110,165,'point','intermediate','mid','SLE','A right beside the lagoon. Yes, crocs live there.'],
 ['Peanut Farm','Ampara','Sri Lanka',6.7839,81.8200,115,170,'point','intermediate','mid','SLE','Two right points off a quiet beach on the edge of Kumana.'],
 ['Okanda','Ampara','Sri Lanka',6.6500,81.7730,120,170,'point','intermediate','mid','SLE','A remote right point at the Kumana temple. Wildlife on the walk in.']
].map((r,i)=>({id:i,slug:r[0].toLowerCase().normalize('NFD').replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,''),
  name:r[0],region:r[1],country:r[2],lat:r[3],lon:r[4],face:r[5],swell:r[6],type:r[7],level:r[8],tide:r[9],season:r[10],note:r[11]}));
