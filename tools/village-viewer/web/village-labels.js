const buildings = {
  "Town Hall":"Hôtel de ville","Builder Hall":"Maison des ouvriers","OTTOs Outpost":"Avant-poste d’O.T.T.O",
  "Capital Hall":"Hôtel de capitale","District Hall":"Hôtel de district","Clan Castle":"Château de clan",
  "Gold Storage":"Réserve d’or","Elixir Storage":"Réservoir d’élixir","Dark Elixir Storage":"Réservoir d’élixir noir",
  "Gold Mine":"Mine d’or","Elixir Collector":"Extracteur d’élixir","Dark Elixir Drill":"Foreuse d’élixir noir",
  "Army Camp":"Camp militaire","Laboratory":"Laboratoire","Barracks":"Caserne","Dark Barracks":"Caserne noire",
  "Spell Factory":"Usine de sorts","Dark Spell Factory":"Usine de sorts noirs","Siege Workshop":"Atelier",
  "Hero Hall":"Hall des héros","Pet House":"Animalerie","Blacksmith":"Forge","Builders Hut":"Cabane d’ouvrier",
  "BOBs Hut":"Cabane de B.O.B","Helper Hut":"Cabane des assistants","Wall":"Rempart","Cannon":"Canon",
  "Archer Tower":"Tour d’archères","Mortar":"Mortier","Air Defense":"Défense antiaérienne","Wizard Tower":"Tour de sorciers",
  "Hidden Tesla":"Tesla camouflée","Air Sweeper":"Propulseur d’air","Bomb Tower":"Tour à bombes","X-Bow":"Arc-X",
  "Inferno Tower":"Tour de l’enfer","Eagle Artillery":"Aigle artilleur","Scattershot":"Catapulte","Spell Tower":"Tour de sorts",
  "Monolith":"Monolithe","Multi Archer Tower":"Tour multi-archères","Ricochet Cannon":"Canon à ricochet",
  "Multi Gear Tower":"Tour multi-équipement","Firespitter":"Cracheur de feu","Revenge Tower":"Tour de vengeance",
  "Super Wizard Tower":"Tour de super sorciers","Crafting Station":"Atelier de fabrication","EmptyHeroFlag":"Bannière de héros",
  "Barbarian King Altar":"Autel du roi","Archer Queen Altar":"Autel de la reine","Grand Warden Altar":"Autel du gardien",
  "Royal Champion Altar":"Autel de la championne","Guardian Building":"Bâtiment du gardien","Squad Barracks":"Caserne d’escouade",
  "Spiky Tower":"Tour à piques","Firecracker Tower":"Tour d’artificière","Bomb":"Bombe","Spring Trap":"Piège à ressort",
  "Air Bomb":"Bombe aérienne","Giant Bomb":"Bombe géante","Seeking Air Mine":"Mine chercheuse","Skeleton Trap":"Piège squelettique",
  "Tornado Trap":"Piège à tornade","Giga Bomb":"Giga bombe","Reinforcement Camp":"Camp de renforts",
  "Star Laboratory":"Laboratoire astral","Healing Hut":"Cabane de guérison","BOB Control":"Centre de B.O.B",
  "Gem Mine":"Mine de gemmes","Clock Tower":"Tour de l’horloge","Battle Machine Altar":"Autel de la machine de combat",
  "Battle Copter Altar":"Autel de l’hélicoptère","Double Cannon":"Double canon","Firecrackers":"Pétards",
  "Crusher":"Broyeur","Guard Post":"Poste de garde","Air Bombs":"Bombes aériennes","Multi Mortar":"Multi-mortier",
  "Roaster":"Rôtissoire","Giant Cannon":"Canon géant","Mega Tesla":"Méga Tesla","Lava Launcher":"Lance-lave",
  "Push Trap":"Piège à poussée","Mine":"Mine","Mega Mine":"Méga mine","Log Trap":"Piège à bûches",
  "Zap Trap":"Piège électrique","Spear Trap":"Piège à lances","Player House":"Maison de clan","Spell Storage":"Réserve de sorts",
  "Spear Thrower":"Lanceur de lances","Multi Cannon":"Multi-canon","Rapid Rockets":"Roquettes rapides",
  "Rocket Artillery":"Artillerie à roquettes","Blast Bow":"Arc explosif","Super Giant Post":"Poste de super géant",
  "Siege Cart Post":"Poste de charrette","Super Dragon Post":"Poste de super dragon","Small Cabin":"Petite cabane",
  "Small Hut":"Petite hutte","Slanted House":"Maison penchée","Thatched Hut":"Hutte de chaume","Wooden House":"Maison en bois",
  "Wooden Cabin":"Cabane en bois","Large House":"Grande maison","Large House2":"Grande maison II",
  "Mini-Minion Hive":"Ruche à gargouilles","Reflector":"Réflecteur","Goblin Thrower":"Lance-gobelins",
  "Goblin Hut":"Hutte gobeline","Goblin Post":"Poste gobelin","Goblin Hall":"Hôtel gobelin",
};
const barracks = {"Super Barbarian":"super barbares","Sneaky Archer":"archères furtives","Super Giant":"super géants",
  "Battle Ram":"béliers","Minion":"gargouilles","Super Wizard":"super sorciers","Rocket Balloon":"ballons à propulsion",
  "Skeleton Barrel":"fûts squelette","Flying Fortress":"forteresses volantes","Raid Cart":"charrettes de raid",
  "Super PEKKA":"super P.E.K.K.A","Hog Rider":"cochons","Super Dragon":"super dragons","Mountain Golem":"golems",
  "Inferno Dragon":"dragons de l’enfer","Mega Sparky":"méga Zappy","Super Miner":"super mineurs"};
const spells = {"Heal":"soin","Jump":"saut","Lightning":"foudre","Rage":"rage","Frost":"gel","Graveyard":"cimetière","Endless Haste":"hâte infinie"};
for (const [k,v] of Object.entries(barracks)) buildings[k+" Barracks"]="Caserne · "+v;
for (const [k,v] of Object.entries(spells)) buildings[k+" Spell Factory"]="Usine · "+v;
const districts = {
  CapitalPeakDistrict:["Sommet de la capitale","Capital Peak"],BarbarianCampDistrict:["Camp barbare","Barbarian Camp"],
  WizardValleyDistrict:["Vallée des sorciers","Wizard Valley"],BalloonLagoonDistrict:["Lagon des ballons","Balloon Lagoon"],
  BuilderWorkshopDistrict:["Atelier des ouvriers","Builder’s Workshop"],DragonCliffDistrict:["Falaises des dragons","Dragon Cliffs"],
  GolemQuarryDistrict:["Carrière des golems","Golem Quarry"],SkeletonParkDistrict:["Parc des squelettes","Skeleton Park"],
  GoblinMinesDistrict:["Mines des gobelins","Goblin Mines"],
};
const englishNames = {
  "OTTOs Outpost":"O.T.T.O’s Outpost", "Builders Hut":"Builder’s Hut", "BOBs Hut":"B.O.B’s Hut",
  "BOB Control":"B.O.B Control", EmptyHeroFlag:"Hero Banner", "Large House2":"Large House II",
  InfernoDragon:"Inferno Dragon", UndeadWrestler:"Undead Wrestler", FireGoat:"Fire Goat",
  BagOfFrostmites:"Bag of Frostmites", AngrySpell:"Angry Spell", ElectroAttack:"Electro Attack",
  Birthday2017:"Birthday 2017", "Santas Surprise":"Santa’s Surprise",
};
export function englishName(key) {
  return Object.hasOwn(englishNames,key) ? englishNames[key] : key;
}

// Display labels only. Keep internal names, IDs and user saves unchanged.
const simplifiedChinese = {
  // Buildings and traps
  "Town Hall":"大本营","Builder Hall":"建筑大师大本营","OTTOs Outpost":"奥仔哨站","Capital Hall":"都城大本营",
  "District Hall":"子城大本营","Clan Castle":"部落城堡","Gold Storage":"储金罐","Elixir Storage":"圣水瓶",
  "Dark Elixir Storage":"暗黑重油罐","Gold Mine":"金矿","Elixir Collector":"圣水收集器","Dark Elixir Drill":"暗黑重油钻井",
  "Army Camp":"兵营","Laboratory":"实验室","Barracks":"训练营","Dark Barracks":"暗黑训练营","Spell Factory":"法术工厂",
  "Dark Spell Factory":"暗黑法术工厂","Siege Workshop":"攻城机器工坊","Hero Hall":"英雄殿堂","Pet House":"战宠小屋",
  "Blacksmith":"铁匠铺","Builders Hut":"建筑工人小屋","BOBs Hut":"博仔小屋","Helper Hut":"助手小屋","Wall":"城墙",
  "Cannon":"加农炮","Archer Tower":"箭塔","Mortar":"迫击炮","Air Defense":"防空火箭","Wizard Tower":"法师塔",
  "Hidden Tesla":"特斯拉电磁塔","Air Sweeper":"空气炮","Bomb Tower":"炸弹塔","X-Bow":"X 连弩","Inferno Tower":"地狱之塔",
  "Eagle Artillery":"天鹰火炮","Scattershot":"投石炮","Spell Tower":"法术塔","Monolith":"巨石碑",
  "Multi Archer Tower":"多管箭塔","Ricochet Cannon":"弹射加农炮","Multi Gear Tower":"多档位箭塔","Firespitter":"喷火器",
  "Revenge Tower":"复仇塔","Super Wizard Tower":"超级法师塔","Crafting Station":"精工工坊","EmptyHeroFlag":"英雄旗",
  "Barbarian King Altar":"野蛮人之王祭坛","Archer Queen Altar":"弓箭女皇祭坛","Grand Warden Altar":"大守护者祭坛",
  "Royal Champion Altar":"飞盾战神祭坛","Guardian Building":"守卫建筑","Squad Barracks":"小队训练营","Spiky Tower":"尖刺塔",
  "Firecracker Tower":"烟花塔","Bomb":"炸弹","Spring Trap":"弹簧陷阱","Air Bomb":"空中炸弹","Giant Bomb":"巨型炸弹",
  "Seeking Air Mine":"搜空地雷","Skeleton Trap":"骷髅陷阱","Tornado Trap":"飓风陷阱","Giga Bomb":"巨型炸弹陷阱",
  "Reinforcement Camp":"援军营地","Star Laboratory":"星空实验室","Healing Hut":"治疗小屋","BOB Control":"博仔控制站",
  "Gem Mine":"宝石矿井","Clock Tower":"时光钟楼","Battle Machine Altar":"战争机器祭坛","Battle Copter Altar":"战斗直升机祭坛",
  "Double Cannon":"双管加农炮","Firecrackers":"防空火炮","Crusher":"撼地巨石","Guard Post":"守卫岗哨",
  "Air Bombs":"防空炸弹发射器","Multi Mortar":"多管迫击炮","Roaster":"熔岩火炮","Giant Cannon":"巨型加农炮",
  "Mega Tesla":"巨型特斯拉电磁塔","Lava Launcher":"熔岩发射器","Push Trap":"隐形弹簧","Mine":"地雷","Mega Mine":"巨型地雷",
  "Log Trap":"滚木陷阱","Zap Trap":"闪电陷阱","Spear Trap":"长矛陷阱","Player House":"村民小屋","Spell Storage":"法术仓库",
  "Spear Thrower":"投矛器","Multi Cannon":"多管加农炮","Rapid Rockets":"速射火箭","Rocket Artillery":"火箭炮",
  "Blast Bow":"爆炸弩","Super Giant Post":"超级巨人岗哨","Siege Cart Post":"攻城炮车岗哨","Super Dragon Post":"超级飞龙岗哨",
  "Small Cabin":"小木屋","Small Hut":"小屋","Slanted House":"斜顶房","Thatched Hut":"茅草屋","Wooden House":"木屋",
  "Wooden Cabin":"木制小屋","Large House":"大房屋","Large House2":"大房屋 II","Mini-Minion Hive":"迷你亡灵巢穴",
  "Reflector":"反射器","Goblin Thrower":"哥布林投掷器","Goblin Hut":"哥布林小屋","Goblin Post":"哥布林岗哨",
  "Goblin Hall":"哥布林大厅",
  // Districts
  "CapitalPeakDistrict":"都城之巅","BarbarianCampDistrict":"野蛮人营地","WizardValleyDistrict":"法师山谷",
  "BalloonLagoonDistrict":"气球环礁","BuilderWorkshopDistrict":"建筑工人工坊","DragonCliffDistrict":"飞龙峭壁",
  "GolemQuarryDistrict":"戈仑石场","SkeletonParkDistrict":"骷髅乐园","GoblinMinesDistrict":"哥布林矿井",
  // units
  "Barbarian":"野蛮人","Archer":"弓箭手","Goblin":"哥布林","Giant":"巨人","Wall Breaker":"炸弹人","Balloon":"气球兵",
  "Wizard":"法师","Healer":"天使","Dragon":"飞龙","PEKKA":"皮卡超人","Minion":"亡灵","Hog Rider":"野猪骑士",
  "Valkyrie":"瓦基丽武神","Golem":"戈仑石人","Witch":"女巫","Lava Hound":"熔岩猎犬","Bowler":"巨石投手","Baby Dragon":"飞龙宝宝",
  "Miner":"掘地矿工","Super Barbarian":"超级野蛮人","Super Archer":"超级弓箭手","Super Wall Breaker":"超级炸弹人",
  "Super Giant":"超级巨人","Ice Wizard":"寒冰法师","Battle Ram":"攻城锤","Royal Ghost":"皇家幽灵",
  "Pumpkin Barbarian Armored":"南瓜铠甲野蛮人","Giant Skeleton":"巨型骷髅","Yeti":"雪怪","Sneaky Goblin":"隐秘哥布林",
  "Super Miner":"超级矿工","Rocket Balloon":"火箭气球兵","Ice Golem":"戈仑冰人","Electro Dragon":"雷电飞龙",
  "Skeleton Barrel":"骷髅气球","Inferno Dragon":"地狱飞龙","Super Valkyrie":"超级武神","Dragon Rider":"龙骑士",
  "Super Witch":"超级女巫","MECHA":"机甲","Party Wizard":"派对法师","Ice Hound":"寒冰猎犬","Super Bowler":"超级巨石投手",
  "Super Dragon":"超级飞龙","Headhunter":"英雄猎手","Super Wizard":"超级法师","Super Minion":"超级亡灵",
  "Ram Rider":"蛮羊骑士","Electro Titan":"雷霆泰坦","Apprentice Warden":"见习守护者","Super Hog Rider":"超级野猪骑士",
  "Barcher":"野蛮弓箭手","Witch Golem":"女巫石人","Hog Wizard":"野猪法师","Lavaloon":"熔岩气球兵","Ruin Witch":"毁灭女巫",
  "Root Rider":"树根骑士","COOKIE":"姜饼人","Firecracker":"烟花炮手","Azure Dragon":"碧蓝飞龙",
  "Barbarian Kicker":"足球野蛮人","Giant Thrower":"巨人投手","Druid":"德鲁伊","Broom Witch":"扫帚女巫",
  "Ice Minion":"寒冰亡灵","Thrower":"投掷手","Tax Collector":"收税员","Snake Barrel":"蛇桶","Mega COOKIE":"巨型姜饼人",
  "Super Yeti":"超级雪怪","Furnace":"烈焰熔炉","Giant Giant":"巨型巨人","KANE":"凯恩","Disarmer":"拆弹兵","YEETer":"抛投手",
  "Defensive YEETer":"防守抛投手","Defensive Disarmer":"防守拆弹兵","Event Meteor Golem":"活动陨石戈仑",
  "Meteor Golem":"陨石戈仑","Elephant Rider":"战象骑士","UndeadWrestler":"亡灵摔跤手","Totem Thrower":"图腾投手",
  "Christmas Yeti":"圣诞雪怪","FireGoat":"火焰山羊",
  // spells
  "Lightning":"闪电法术","Healing":"疗伤法术","Rage":"狂暴法术","Jump":"弹跳法术","Freeze":"冰冻法术",
  "Santas Surprise":"圣诞惊喜","Poison":"毒药法术","Earthquake":"地震法术","Haste":"急速法术","Clone":"镜像法术",
  "Skeleton Spell":"骷髅法术","Birthday2017":"生日法术 2017","Bat Spell":"蝙蝠法术","Invisibility":"隐形法术",
  "Recall":"召回法术","Overgrowth":"蔓生法术","BagOfFrostmites":"冰霜虫袋","Yellow Card":"黄牌",
  "Debris Explosion 2":"碎片爆炸 II","Revive":"复苏法术","Ice Block":"冰封法术","Totem Spell":"图腾法术",
  "AngrySpell":"愤怒法术","Heroic Spell":"英雄法术",
  // sieges
  "Wall Wrecker":"攻城战车","Battle Blimp":"攻城飞艇","Stone Slammer":"攻城气球","Siege Barracks":"攻城训练营",
  "Log Launcher":"攻城滚木车","Flame Flinger":"攻城烈焰车","Battle Drill":"攻城钻地机","Troop Launcher":"部队发射器",
  "Air Troop Launcher":"空军发射器",
  // squads
  "Barcher Squad":"野蛮弓箭手小队","Giant Wizard Squad":"巨人法师小队","Wall Breaker Squad":"炸弹人小队",
  "Minion Squad":"亡灵小队","Balloon Squad":"气球兵小队","Golemwitch Squad":"石人女巫小队","Hog Rider Squad":"野猪骑士小队",
  "Miner Squad":"矿工小队","Healer Squad":"天使小队","PEKKA Etitan Squad":"皮卡泰坦小队","Dragon Squad":"飞龙小队",
  "Baby Dragon Squad":"飞龙宝宝小队",
  // heroes
  "Archer Queen":"弓箭女皇","Barbarian King":"野蛮人之王","Dragon Duke":"飞龙公爵","Grand Warden":"大守护者",
  "Minion Prince":"亡灵王子","Royal Champion":"飞盾战神",
  // equipment
  "Action Figure":"行动玩偶","Archer Puppet":"弓箭手玩偶","Barbarian Puppet":"野蛮人玩偶","Blizzard Axe":"暴风雪战斧",
  "Cosmic Portal":"星际传送门","Dark Crown":"暗黑王冠","Dark Orb":"暗黑法球","Draconic Counter":"龙之反击",
  "Earthquake Boots":"地震战靴","Electro Boots":"雷电战靴","ElectroAttack":"雷电攻击","Eternal Tome":"永恒之书",
  "Fire Heart":"烈焰之心","Fireball":"火球","Flame Blower":"火焰喷射器","Frost Charm":"冰霜护符","Frozen Arrow":"冰冻箭",
  "Giant Arrow":"巨型箭矢","Giant Gauntlet":"巨型手套","Haste Vial":"急速药瓶","Healer Puppet":"天使玩偶",
  "Healing Tome":"治疗之书","Henchmen Puppet":"随从玩偶","Heroic Torch":"英雄火炬","Hog Rider Puppet":"野猪骑士玩偶",
  "Invisibility Vial":"隐形药瓶","Lavaloon Puppet":"熔岩气球玩偶","Life Gem":"生命宝石","Magic Mirror":"魔法镜",
  "Metal Pants":"金属战裤","Meteor Staff":"陨石法杖","Monolith Arrow":"巨石碑之箭","Noble Iron":"贵族之铁",
  "Rage Gem":"狂暴宝石","Rage Vial":"狂暴药瓶","Rocket Backpack":"火箭背包","Rocket Spear":"火箭长矛","Royal Gem":"皇家宝石",
  "Seeking Shield":"追踪盾牌","Shield Brooch":"护盾胸针","Snake Bracelet":"灵蛇手镯","Spiky Ball":"尖刺球",
  "Stick Horse":"木马","Stun Blaster":"眩晕炮","Vampstache":"吸血胡须",
  // pets
  "Angry Jelly":"愤怒水母","Crow":"乌鸦","Diggy":"挖挖","Electro Owl":"闪枭","Frosty":"冰牙","LASSI":"莱希",
  "Mighty Yak":"大牦","Phoenix":"凤凰","Poison Lizard":"毒蜥","Sneezy":"喷嚏龙","Spirit Fox":"灵狐","Unicorn":"独角",
  // Builder Base and Clan Capital
  "Raged Barbarian":"狂暴野蛮人","Sneaky Archer":"隐秘弓箭手","Beta Minion":"异变亡灵","Boxer Giant":"拳击巨人",
  "Bomber":"炸弹兵","Power PEKKA":"超级皮卡","Cannon Cart":"加农炮战车","Drop Ship":"骷髅气球飞艇","Night Witch":"暗夜女巫",
  "Hog Glider":"野猪飞骑","Electrofire Wizard":"电火法师","Battle Machine":"战争机器","Battle Copter":"战斗直升机",
  "Flying Fortress":"飞行堡垒","Hog Squad":"野猪骑士小队","InfernoDragon":"地狱飞龙","Mega Sparky":"超级电磁炮",
  "Mountain Golem":"高山戈仑","Rocket Balloon Squad":"火箭气球小队","Siege Cart Squad":"攻城炮车小队",
  "Skeleton Barrel Squad":"骷髅气球小队","Sneaky Archer Squad":"隐秘弓箭手小队","Super PEKKA":"超级皮卡","Frost":"冰霜法术",
  "Graveyard":"墓园法术","Heal":"疗伤法术","Endless Haste":"无尽急速法术","Raid Cart":"突袭炮车",
};
for (const key of Object.keys(barracks)) {
  if (simplifiedChinese[key]) simplifiedChinese[key+" Barracks"] = simplifiedChinese[key]+"训练营";
}
for (const key of Object.keys(spells)) {
  if (simplifiedChinese[key]) simplifiedChinese[key+" Spell Factory"] = simplifiedChinese[key]+"工厂";
}

export function itemLabel(key, lang) {
  if (lang === "zh-CN" && Object.hasOwn(simplifiedChinese,key)) return simplifiedChinese[key];
  return englishName(key);
}

// At most two characters fit in a deployment card slot without artwork.
const shortEquipment = {
  "Action Figure":"玩偶", "Archer Puppet":"弓手", "Barbarian Puppet":"蛮兵", "Dark Crown":"王冠",
  "Dark Orb":"法球", "Draconic Counter":"反击", "Fire Heart":"焰心", "Giant Arrow":"巨箭",
  "Giant Gauntlet":"手套", "Heroic Torch":"火炬", "Magic Mirror":"魔镜", "Rocket Backpack":"背包",
  "Rocket Spear":"长矛", "Spiky Ball":"刺球",
};
export function equipmentLabel(key, lang) {
  return lang === "zh-CN" && Object.hasOwn(shortEquipment, key) ? shortEquipment[key] : itemLabel(key, lang);
}

// Older imported army lists include a French hall prefix and a source in
// parentheses. Translate those display labels only, leaving save keys intact.
export function armyLabel(name,lang) {
  if(!["en","zh-CN"].includes(lang) || !/^HDV \d{2} - .+ \(.+\)$/.test(name)) return name;
  if (lang==="zh-CN") return name.replace(/^HDV (\d+)/,"$1 本")
    .replace("dérivée de la liste HDV 10 ClanWarden","改编自 ClanWarden 的 10 本配兵")
    .replace("Super Yétis","超级雪怪").replace("Ballons fusée","火箭气球兵");
  return name.replace(/^HDV /,"TH ")
    .replace("dérivée de la liste HDV 10 ClanWarden","adapted from the TH 10 ClanWarden list")
    .replace("Super Yétis","Super Yetis").replace("Ballons fusée","Rocket Balloons");
}
export function label(key,lang) {
  if (lang==="zh-CN") return itemLabel(key,lang);
  return districts[key]?.[lang==="fr"?0:1] ?? (lang==="fr" ? buildings[key] : null) ?? englishName(key);
}
