"""店面裝潢。整體風格（THEMES，欄位 theme）一次換掉櫃檯與座位區：櫃檯的前櫃檯、後檯櫃子、地板、牆面、風格燈光（PARTS 的款式，
不單獨賣），座位區的牆、天花板、地板、窗、桌椅、風格吊燈（render/seating.py 的 STYLES）——兩區一定同一個風格（使用者 2026-11-07）。
其他是小物：櫃檯畫面（COUNTER_SLOTS）的菜單看板、咖啡機配色、燈光、杯子圖案、POS、掛畫與植物（可以多個）；
座位區（SEAT_SLOTS）的掛畫、植物（可以多個）、地毯、吊燈。燈光與吊燈的預設款「風格燈光／風格吊燈」跟著整體風格。

只改外觀、不影響平衡。款式用營業額買（`price`，跟設備升級一樣花錢包）或用每日／每週挑戰的章數兌換（`stamps`，限定款）；
買到的是有簽章的紀錄（`decor_<key>`，在 Stats.data["owned"]），選用的存在設定檔 `decor`（沒買的款式讀檔時退回預設）。
畫面在 render/shop.py（paint_room、paint_counter_body、paint_decor_*），配色與開關從 `palette()` 取。
"""

# 單選的欄位：每個欄位第一個是預設款（一直擁有）；掛畫與植物可以同時擺好幾個
SINGLE = ("theme", "board", "machine", "lighting", "cup", "pos", "seat_art", "seat_rug", "seat_lamp",
          "cat_coat", "cat_collar", "cat_size", "cat_bed", "cat_tree",
          "dog_coat", "dog_collar", "dog_bed", "rabbit_coat", "rabbit_collar", "rabbit_house",
          "bird_kind", "bird_collar", "bird_swing")
MULTI = ("paintings", "plants", "seat_plants")
SLOTS = SINGLE + MULTI
# 整體風格兩區共用（商店「裝潢」分頁最上面、佈置的兩個分頁都有）；座位區的小物 render/seating.py 畫；其他是櫃檯畫面的小物
SEAT_SLOTS = ("seat_art", "seat_plants", "seat_rug", "seat_lamp")
CAT_SLOTS = ("cat_coat", "cat_collar", "cat_size", "cat_bed", "cat_tree")     # 店貓：毛色、項圈、體型、貓窩（甜點櫃上）、貓跳台（座位區）
PET_SLOTS = ("dog_coat", "dog_collar", "dog_bed", "rabbit_coat", "rabbit_collar", "rabbit_house",
             "bird_kind", "bird_collar", "bird_swing")
# 其他動物（使用者 2026-11-13）：狗、兔子在座位區地上，鳥在櫃檯看板中間的鳥鞦韆；預設款＝不養。
# 項圈跟店貓同四款（同日加的；`<動物>_collar_<款>` 對到 render/cat.py 的 COLLARS["collar_<款>"]）；
# 設備（同日加的，像店貓的貓窩、貓跳台）：狗窩、兔子窩放在座位區地上固定的位置，睡覺時回窩裡睡；鳥鞦韆換款式
PET_ANIMAL_SLOTS = ("dog_coat", "rabbit_coat", "bird_kind")   # 養哪一隻（有客流加成）；其他是飾品
COUNTER_SLOTS = tuple(s for s in SLOTS if s not in SEAT_SLOTS and s not in CAT_SLOTS and s not in PET_SLOTS and s != "theme")
SLOT_NAME = {"theme": "整體風格", "board": "菜單看板", "machine": "咖啡機配色",
             "lighting": "燈光", "cup": "杯子圖案", "pos": "POS 機", "seat_art": "座位區掛畫", "seat_rug": "座位區地毯", "seat_lamp": "座位區吊燈",
             "seat_plants": "座位區植物", "paintings": "牆上掛畫", "plants": "植物與花",
             "cat_coat": "店貓的毛色", "cat_collar": "店貓的項圈", "cat_size": "店貓的體型", "cat_bed": "貓窩", "cat_tree": "貓跳台",
             "dog_coat": "店狗", "rabbit_coat": "兔子", "bird_kind": "鸚鵡",
             "dog_collar": "店狗的項圈", "rabbit_collar": "兔子的項圈", "bird_collar": "鸚鵡的項圈",
             "dog_bed": "狗窩", "rabbit_house": "兔子窩", "bird_swing": "鳥鞦韆"}
MAX_PAINTINGS = 4          # 牆上掛畫的位置數
MAX_PLANTS = 6             # 六個位置：後檯左邊兩處、前櫃檯兩處（STAND_SPOTS）＋天花板左右兩個吊盆（HANG_SPOTS）
# 座位區植物每一款有自己固定的位置（render/seating.py），全部都能同時擺

# key: (欄位, 名稱, 台幣價格, 挑戰章數, 說明)。價格與章數都是 0＝預設款。名稱、說明是繁中原文，顯示時才 T()
ITEMS = {
    "theme_wood": ("theme", "暖木咖啡廳", 0, 0, "暖木前櫃檯與抽屜、深色牆、木地板；座位區是灰泥牆配木牆板、木梁、橡木地板、綠色吊燈、曲木椅"),
    "theme_industrial": ("theme", "工業風", 100000, 0, "清水模前櫃檯、黑木抽屜、紅磚牆、水泥地、黑色工業吊燈；座位區有外露風管、黑鐵格窗、愛迪生燈泡、鐵椅"),
    "theme_minimal": ("theme", "日系白", 100000, 0, "白漆前櫃檯、淺橡木抽屜、奶油色牆、淺木地板、紙燈籠；座位區是白牆、亞麻窗簾、嵌燈與紙燈、白蠟木椅"),
    "theme_retro": ("theme", "復古老店", 80000, 0, "紅木前櫃檯與抽屜、墨綠牆、黑白格磁磚、愛迪生燈泡；座位區是墨綠牆配紅木牆板、紅皮沙發"),
    "theme_harbor": ("theme", "港邊藍白", 80000, 0, "青綠前櫃檯、藏青抽屜、白色地鐵磚牆、藍白格磁磚、暖黃球燈；座位區是地鐵磚牆、藏青色木椅"),
    "theme_study": ("theme", "書房", 90000, 0, "黑木前櫃檯、墨綠抽屜、直條木牆板、人字拼木地板；座位區是整面木牆、綠皮沙發與綠罩檯燈"),
    "theme_marble": ("theme", "大理石", 120000, 0, "大理石前櫃檯、白漆抽屜、櫻花粉牆、大理石地、星星燈串；座位區是粉牆配白牆板、金框窗、絲絨椅"),
    "chalk": ("board", "黑板", 0, 0, "原本的黑板看板"),
    "frame": ("board", "木框看板", 3000, 0, "四塊看板都裝上木框"),
    "minimal": ("board", "白底極簡", 3500, 0, "白底深字，乾淨的菜單"),
    "gold_frame": ("board", "金框看板", 4500, 0, "四塊看板都裝上黃銅色的框"),
    "kraft": ("board", "牛皮紙看板", 3500, 0, "牛皮紙色底、深褐字的手寫風菜單"),
    "neon": ("board", "霓虹看板", 0, 12, "紫黑底、粉紅霓虹字與發光邊框（挑戰限定）"),
    "silver": ("machine", "銀色", 0, 0, "原本的機身顏色（銀色、拉桿機是銅色）"),
    "black": ("machine", "霧黑", 4000, 0, "所有咖啡機改成霧黑烤漆"),
    "cream_m": ("machine", "奶油白", 4500, 0, "所有咖啡機改成復古的奶油白烤漆"),
    "green_m": ("machine", "復古綠", 5000, 0, "所有咖啡機改成老咖啡館常見的復古綠烤漆"),
    "red_m": ("machine", "霧紅", 5000, 0, "所有咖啡機改成霧面紅色烤漆"),
    "blue_m": ("machine", "霧藍", 5000, 0, "所有咖啡機改成霧面深藍色烤漆"),
    "pink_m": ("machine", "粉彩", 5000, 0, "所有咖啡機改成淡淡的粉紅色烤漆"),
    "yellow_m": ("machine", "奶油黃", 4500, 0, "所有咖啡機改成明亮的奶油黃烤漆"),
    "mint_m": ("machine", "薄荷綠", 5000, 0, "所有咖啡機改成清爽的薄荷綠烤漆"),
    "lt_style": ("lighting", "風格燈光", 0, 0, "跟著整體風格的燈（暖木是一般照明、工業風是黑色吊燈、日系白是紙燈籠…）"),
    "pendant": ("lighting", "暖黃球燈", 3000, 0, "三盞垂下來的暖黃球形吊燈"),
    "industrial": ("lighting", "工業吊燈", 4500, 0, "黑色圓罩吊燈，一束束往下打"),
    "fairy": ("lighting", "星星燈串", 3500, 0, "沿著牆面垂下來的暖黃小燈串"),
    "lantern": ("lighting", "紙燈籠", 3500, 0, "三盞圓圓的白色紙燈籠，光線柔和"),
    "edison": ("lighting", "愛迪生燈泡", 4000, 0, "裸露的復古燈泡，看得到裡面發亮的燈絲"),
    "neon_sign": ("lighting", "霓虹招牌", 0, 15, "牆上亮著粉紅與藍色的咖啡杯霓虹招牌（挑戰限定）"),
    "plain": ("cup", "素面", 0, 0, "原本的紙杯與杯盤"),
    "stripe": ("cup", "條紋", 2000, 0, "紙杯隔熱套與杯盤邊緣加上條紋"),
    "dots": ("cup", "圓點", 2500, 0, "紙杯隔熱套與杯盤邊緣加上圓點"),
    "brand": ("cup", "店標", 3500, 0, "紙杯隔熱套印上店標、杯盤邊緣一圈金線"),
    "hearts": ("cup", "愛心", 3000, 0, "紙杯隔熱套與杯盤邊緣加上小愛心"),
    "waves": ("cup", "波浪", 2800, 0, "紙杯隔熱套加上一圈圈波浪線"),
    "stars": ("cup", "星星", 2800, 0, "紙杯隔熱套與杯盤邊緣加上金色小星星"),
    "leaf": ("cup", "小葉子", 2800, 0, "紙杯隔熱套加上一排綠色小葉子"),
    "pos_white": ("pos", "經典白", 0, 0, "原本的白色螢幕、黑框 POS"),
    "pos_black": ("pos", "暗黑模式", 3500, 0, "深色螢幕、淺色字，黑色機身"),
    "pos_wood": ("pos", "木質", 4000, 0, "木框與木色立架，米色螢幕，跟暖木店面很搭"),
    "pos_pink": ("pos", "粉彩", 3500, 0, "粉紅色機身與立架，淡粉紅螢幕"),
    "pos_gold": ("pos", "黑金", 0, 18, "深色螢幕配金色字與金邊機身（挑戰限定）"),
    "sart_frames": ("seat_art", "三幅抽象畫", 0, 0, "沙發牆上原本的三幅小畫，顏色跟著座位區風格"),
    "sart_posters": ("seat_art", "復古咖啡海報", 25000, 0, "三張直式的老海報：紅底咖啡杯、奶油色咖啡豆、藍綠色手沖壺"),
    "sart_chalk": ("seat_art", "手繪黑板", 28000, 0, "一大面木框黑板，用粉筆畫著冒煙的咖啡杯與今日推薦"),
    "sart_map": ("seat_art", "咖啡產地地圖", 32000, 0, "裱框的大幅世界地圖，赤道兩側的咖啡帶上標著一個個產地"),
    "sart_gallery": ("seat_art", "照片牆", 36000, 0, "大大小小的黑框老照片拼成一整面牆"),
    "sart_clock": ("seat_art", "車站大鐘", 40000, 0, "一座大圓鐘配兩邊的小畫，指針會隨現在的時間走"),
    "srug_plain": ("seat_rug", "素色地毯", 0, 0, "主座位區原本的素色地毯，顏色跟著座位區風格"),
    "srug_stripe": ("seat_rug", "條紋地毯", 20000, 0, "米白與暖色相間的寬條紋"),
    "srug_check": ("seat_rug", "格紋地毯", 26000, 0, "大格子的蘇格蘭格紋"),
    "srug_persian": ("seat_rug", "波斯地毯", 48000, 0, "深紅底、金色花邊與中央大圓花紋"),
    "slamp_style": ("seat_lamp", "風格吊燈", 0, 0, "跟著座位區風格的吊燈（綠色燈罩、裸燈泡或紙燈）"),
    "slamp_globe": ("seat_lamp", "玻璃球燈", 30000, 0, "透明的玻璃球裡亮著一顆暖黃燈泡"),
    "slamp_rattan": ("seat_lamp", "藤編吊燈", 34000, 0, "大大的藤編燈罩，燈光從縫隙灑下來"),
    "slamp_brass": ("seat_lamp", "黃銅吊燈", 42000, 0, "拋光的金色黃銅燈罩"),
    "slamp_fairy": ("seat_lamp", "天花板燈串", 55000, 0, "拿掉吊燈，天花板拉起一條條暖黃的小燈串"),
    "splant_fig": ("seat_plants", "琴葉榕", 45000, 0, "左前方地上一大盆琴葉榕，寬大的葉子"),
    "splant_monstera": ("seat_plants", "龜背芋", 35000, 0, "左邊大窗旁的地上一盆裂葉的龜背芋"),
    "splant_hang": ("seat_plants", "窗前吊籃", 28000, 0, "大窗前垂下兩個麻繩吊籃（擴了轉角窗景座，右窗也有）"),
    "splant_vine": ("seat_plants", "窗頂垂藤", 30000, 0, "窗戶上方一條層板，黃金葛從上面垂下來"),
    "splant_vase": ("seat_plants", "桌上小花", 22000, 0, "每張兩人桌中間擺一支插著小花的玻璃瓶"),
    "art_beans": ("paintings", "咖啡豆插畫", 2500, 0, "深底色上散落的咖啡豆"),
    "art_latte": ("paintings", "拉花畫", 2500, 0, "俯視的拿鐵拉花"),
    "art_hills": ("paintings", "山景畫", 3000, 0, "遠山與朝霞"),
    "art_poster": ("paintings", "復古海報", 2800, 0, "老式咖啡廣告海報：紅底、大咖啡杯"),
    "art_map": ("paintings", "產地地圖", 3200, 0, "標著咖啡產地的世界地圖"),
    "art_clock": ("paintings", "掛鐘", 3500, 0, "圓形木框的掛鐘，指針會隨現在的時間走"),
    "art_photo": ("paintings", "老照片", 0, 8, "泛黃的老咖啡館照片（挑戰限定）"),
    "art_gold": ("paintings", "金咖啡杯", 0, 20, "深色底上閃著金光的咖啡杯（挑戰限定）"),
    "art_cherry": ("paintings", "咖啡櫻桃", 2800, 0, "枝頭上紅通通的咖啡果實"),
    "art_moka": ("paintings", "摩卡壺素描", 3000, 0, "米色紙上的摩卡壺線稿"),
    "art_abstract": ("paintings", "抽象色塊", 3200, 0, "暖色系的幾何色塊，現代感"),
    "art_cat": ("paintings", "窗邊的貓", 0, 10, "趴在窗台上曬太陽的橘貓（挑戰限定）"),
    "plant_pot": ("plants", "小盆栽", 1500, 0, "後檯上的一盆綠色小盆栽"),
    "plant_vase": ("plants", "乾燥花", 1800, 0, "前櫃檯上的乾燥花瓶"),
    "plant_hang": ("plants", "吊蘭", 2200, 0, "從天花板垂下來的吊蘭"),
    "plant_cactus": ("plants", "仙人掌", 1500, 0, "後檯左邊的一盆圓圓的仙人掌"),
    "plant_fern": ("plants", "蕨類盆栽", 2000, 0, "前櫃檯上垂著葉子的蕨類"),
    "plant_succulent": ("plants", "多肉組盆", 1600, 0, "長方形木盆裡排著三株多肉"),
    "plant_olive": ("plants", "橄欖樹", 2600, 0, "細細的枝幹和銀綠色的小葉子"),
    "plant_tulip": ("plants", "鬱金香瓶花", 2000, 0, "玻璃瓶裡插著幾支粉紅鬱金香"),
    "plant_ivy": ("plants", "黃金葛", 2400, 0, "從天花板右邊垂下來的黃金葛"),
    "cat_orange": ("cat_coat", "橘虎斑", 0, 0, "店裡的橘色虎斑貓，胸口一塊白"),
    "cat_black": ("cat_coat", "黑貓", 20000, 0, "全身烏黑、金黃色眼睛"),
    "cat_grey": ("cat_coat", "灰虎斑", 20000, 0, "銀灰色的虎斑，藍綠色眼睛"),
    "cat_calico": ("cat_coat", "三花貓", 25000, 0, "白底上一塊橘、一塊黑"),
    "cat_tuxedo": ("cat_coat", "賓士貓", 25000, 0, "黑色的背、白色的胸口與四隻白襪子"),
    "collar_none": ("cat_collar", "不戴項圈", 0, 0, "什麼都不戴"),
    "collar_bell": ("cat_collar", "鈴鐺項圈", 6000, 0, "紅色項圈掛一顆金色小鈴鐺，走路時晃呀晃"),
    "collar_blue": ("cat_collar", "藍色皮項圈", 6000, 0, "深藍色皮項圈與銀色名牌"),
    "collar_bandana": ("cat_collar", "格紋領巾", 9000, 0, "脖子上綁一條紅色的三角領巾"),
    "collar_bow": ("cat_collar", "蝴蝶結", 12000, 0, "粉紅色的大蝴蝶結"),
    "size_normal": ("cat_size", "一般體型", 0, 0, "不大不小的成貓"),
    "size_small": ("cat_size", "小個子", 12000, 0, "比一般小一號，看起來像還沒長大"),
    "size_big": ("cat_size", "大個子", 18000, 0, "大一號的大貓，坐在玻璃櫃上很有份量"),
    "bed_none": ("cat_bed", "沒有貓窩", 0, 0, "貓直接睡在甜點櫃的玻璃上"),
    "bed_box": ("cat_bed", "紙箱", 3000, 0, "一個普通的紙箱——貓最喜歡的那種"),
    "bed_cushion": ("cat_bed", "圓形軟墊", 15000, 0, "放在甜點櫃上的圓形絨布軟墊"),
    "bed_basket": ("cat_bed", "藤編貓籃", 22000, 0, "鋪著毯子的藤編籃子"),
    "tree_none": ("cat_tree", "沒有貓跳台", 0, 0, "座位區沒有貓跳台"),
    "tree_small": ("cat_tree", "小貓跳台", 45000, 0, "座位區左前方一座麻繩柱子的小跳台，貓會跳上去睡"),
    "tree_tall": ("cat_tree", "落地貓爬架", 80000, 0, "兩層平台的落地爬架，頂端吊著一顆小球"),
    "dog_none": ("dog_coat", "不養狗", 0, 0, "店裡沒有狗"),
    "dog_tan": ("dog_coat", "赤柴", 50000, 0, "立耳、捲尾巴，臉頰和肚子是米白色；在座位區晃，熟客來了搖著尾巴過去"),
    "dog_blacktan": ("dog_coat", "黑柴", 55000, 0, "黑色的背，眉毛、臉頰和腳是黃褐色"),
    "dog_cream": ("dog_coat", "奶油色垂耳狗", 55000, 0, "垂下來的耳朵、長長的尾巴，毛色像奶油"),
    "dog_collar_none": ("dog_collar", "不戴項圈", 0, 0, "什麼都不戴"),
    "dog_collar_bell": ("dog_collar", "鈴鐺項圈", 6000, 0, "紅色項圈掛一顆金色鈴鐺，跑過來時叮叮響"),
    "dog_collar_blue": ("dog_collar", "藍色皮項圈", 6000, 0, "深藍色皮項圈與銀色名牌"),
    "dog_collar_bandana": ("dog_collar", "格紋領巾", 9000, 0, "脖子上綁一條紅色的三角領巾"),
    "dog_collar_bow": ("dog_collar", "蝴蝶結", 12000, 0, "粉紅色的大蝴蝶結"),
    "dogbed_none": ("dog_bed", "不放狗窩", 0, 0, "睡在地上"),
    "dogbed_cushion": ("dog_bed", "方形軟墊", 15000, 0, "厚厚的格紋軟墊，睡覺時會回來趴在上面"),
    "dogbed_basket": ("dog_bed", "藤編大籃", 18000, 0, "鋪了毯子的藤編大籃子，睡覺時窩進去"),
    "dogbed_house": ("dog_bed", "木頭狗屋", 25000, 0, "紅屋頂的小木屋，睡覺時鑽進去，從門口看得到牠"),
    "rabbit_none": ("rabbit_coat", "不養兔子", 0, 0, "店裡沒有兔子"),
    "rabbit_white": ("rabbit_coat", "白兔", 30000, 0, "全身雪白、粉紅色的耳朵；在座位區的地上一跳一跳"),
    "rabbit_lop": ("rabbit_coat", "垂耳灰兔", 32000, 0, "灰色的毛、兩隻耳朵垂在臉旁邊"),
    "rabbit_dutch": ("rabbit_coat", "黑白兔", 32000, 0, "白色的臉和前半身，耳朵、眼睛周圍和後半身是黑色"),
    "rabbit_collar_none": ("rabbit_collar", "不戴項圈", 0, 0, "什麼都不戴"),
    "rabbit_collar_bell": ("rabbit_collar", "鈴鐺項圈", 5000, 0, "紅色細項圈掛一顆小鈴鐺，一跳一跳地響"),
    "rabbit_collar_blue": ("rabbit_collar", "藍色皮項圈", 5000, 0, "深藍色細皮項圈與小小的銀色名牌"),
    "rabbit_collar_bandana": ("rabbit_collar", "格紋領巾", 7000, 0, "下巴底下綁一條紅色的小三角領巾"),
    "rabbit_collar_bow": ("rabbit_collar", "蝴蝶結", 9000, 0, "粉紅色的蝴蝶結"),
    "rhouse_none": ("rabbit_house", "不放兔子窩", 0, 0, "睡在地上"),
    "rhouse_hay": ("rabbit_house", "乾草墊", 8000, 0, "一塊編起來的乾草墊，睡覺時回來縮在上面"),
    "rhouse_hut": ("rabbit_house", "草編小屋", 12000, 0, "圓圓的草編小屋，睡覺時鑽進去"),
    "rhouse_wood": ("rabbit_house", "木頭小屋", 15000, 0, "有屋頂和圓門的木頭小屋，睡覺時躲在裡面"),
    "bird_none": ("bird_kind", "不養鳥", 0, 0, "店裡沒有鳥"),
    "bird_budgie": ("bird_kind", "虎皮鸚鵡", 30000, 0, "綠色身體、黃色的臉；站在看板中間的鳥鞦韆上，會跳來跳去、理毛、拍翅膀"),
    "bird_cockatiel": ("bird_kind", "玄鳳鸚鵡", 36000, 0, "灰色身體、黃色的頭和羽冠，臉頰有一塊橘色"),
    "bird_java": ("bird_kind", "文鳥", 28000, 0, "灰色身體、黑色的頭、白臉頰和粉紅色的大嘴巴"),
    "bird_collar_none": ("bird_collar", "不戴項圈", 0, 0, "什麼都不戴"),
    "bird_collar_bell": ("bird_collar", "鈴鐺項圈", 4000, 0, "細細的紅色項圈掛一顆迷你鈴鐺"),
    "bird_collar_blue": ("bird_collar", "藍色皮項圈", 4000, 0, "細細的深藍色項圈與迷你銀牌"),
    "bird_collar_bandana": ("bird_collar", "格紋領巾", 6000, 0, "脖子上一條小小的紅色三角領巾"),
    "bird_collar_bow": ("bird_collar", "蝴蝶結", 8000, 0, "粉紅色的小蝴蝶結"),
    "bswing_wood": ("bird_swing", "木頭鞦韆", 0, 0, "三角吊架掛一根木頭橫桿"),
    "bswing_ring": ("bird_swing", "圓環鞦韆", 8000, 0, "大圓環底下一根橫桿，晃起來像盪鞦韆"),
    "bswing_rope": ("bird_swing", "彩色麻繩棲木", 10000, 0, "彩色麻繩捲成的橫桿，抓起來比較好站"),
    "bswing_toy": ("bird_swing", "掛玩具的鞦韆", 12000, 0, "橫桿兩端掛著鈴鐺和木珠串，鞦韆一晃就跟著搖"),
}
DEFAULTS = {slot: next(k for k, v in ITEMS.items() if v[0] == slot) for slot in SINGLE}
# 整體風格的內容：櫃檯畫面的前櫃檯、後檯櫃子、地板、牆面（PARTS／LOOK 的 key）、風格燈光（paint_decor_wall 的燈），座位區的 STYLES key
THEMES = {
    "theme_wood": dict(counter="wood", cabinet="cab_wood", floor="wood_floor", wall="dark", light="none", seat="wood"),
    "theme_industrial": dict(counter="concrete_c", cabinet="cab_black", floor="concrete", wall="brick", light="industrial", seat="industrial"),
    "theme_minimal": dict(counter="whitepaint", cabinet="cab_oak", floor="light_floor", wall="cream", light="lantern", seat="minimal"),
    "theme_retro": dict(counter="redwood", cabinet="cab_red", floor="tile", wall="green", light="edison", seat="retro"),
    "theme_harbor": dict(counter="teal", cabinet="cab_navy", floor="navy_tile", wall="subway", light="pendant", seat="harbor"),
    "theme_study": dict(counter="blackwood", cabinet="cab_green", floor="herring", wall="panel", light="none", seat="study"),
    "theme_marble": dict(counter="marble", cabinet="cab_white", floor="marble_floor", wall="pink", light="fairy", seat="marble"),
}
PARTS = ("counter", "cabinet", "floor", "wall")
PART_DEFAULT = {part: THEMES["theme_wood"][part] for part in PARTS}
# 舊版的座位區風格（seating 欄位）買過就算有那個整體風格；舊版單獨賣的前櫃檯、櫃子、地板、牆面不賣了，花的錢退回錢包（stats._apply_purchase）
LEGACY_THEME = {"seat_wood": "theme_wood", "seat_industrial": "theme_industrial", "seat_minimal": "theme_minimal"}
RETIRED = {f"decor_{k}" for k in ("marble", "blackwood", "whitepaint", "teal", "redwood", "concrete_c", "cab_black", "cab_white",
                                    "cab_green", "cab_navy", "cab_red", "cab_oak", "tile", "concrete", "terracotta", "navy_tile",
                                    "herring", "marble_floor", "brick", "cream", "green", "navy", "pink", "subway", "panel")}
# 植物的位置：檯面上四處（後檯左邊兩處、前櫃檯兩處）與天花板左右兩個吊盆。每一款有偏好的位置，被佔了就換到同類的空位
STAND_SPOTS = 4
HANG_SPOTS = 2
PLANT_HOME = {"plant_pot": 0, "plant_cactus": 1, "plant_vase": 2, "plant_fern": 3, "plant_succulent": 0,
              "plant_olive": 3, "plant_tulip": 2, "plant_hang": 0, "plant_ivy": 1}
HANGING = ("plant_hang", "plant_ivy")

# 每個款式的畫面設定；沒列的 key 沿用預設款（render/shop.py 的 STORE）
LOOK = {
    "marble": {"front": ("#d8d4cc", "#a8a49c"), "top": ("#f4f1ea", "#cfc9bd"), "logo": "#3a342c", "shelf": "#a8a49c"},
    "blackwood": {"front": ("#3a2a22", "#1c1410"), "top": ("#8a6a4a", "#5a4430"), "logo": "#e8c88a", "shelf": "#4a3a2e"},
    "whitepaint": {"front": ("#e8e4dc", "#c8c2b6"), "top": ("#faf7f0", "#d8d2c4"), "logo": "#6a5a48", "shelf": "#c8c2b6"},
    "teal": {"front": ("#2e5a56", "#1a3a38"), "top": ("#d8c49a", "#b0966a"), "logo": "#f0e2c0", "shelf": "#3a6a64"},
    "redwood": {"front": ("#5a2e22", "#341810"), "top": ("#a8744a", "#6a4430"), "logo": "#f0d09a", "shelf": "#6a3a2a"},
    "cab_black": {"cab": ("#3a2a22", "#1c1410"), "cab_line": "#5a4436", "handle": "#c9a35a"},
    "cab_white": {"cab": ("#e8e4dc", "#c4beb2"), "cab_line": "#faf7f0", "handle": "#9a9a9e"},
    "cab_green": {"cab": ("#2e4a3a", "#1a2c22"), "cab_line": "#4a6a56", "handle": "#c9a35a"},
    "cab_navy": {"cab": ("#2a3a5a", "#16203a"), "cab_line": "#4a5c80", "handle": "#b8c0cc"},
    "cab_red": {"cab": ("#6a3226", "#3e1c14"), "cab_line": "#8a4c3a", "handle": "#e0b86a"},
    "tile": {"floor": ("#3a3a3e", "#d8d4cc"), "floor_pat": "check"},
    "terracotta": {"floor": ("#a85c3c", "#7a4228")},
    "navy_tile": {"floor": ("#26385a", "#e0e2e6"), "floor_pat": "check"},
    "concrete": {"floor": ("#6a6c70", "#4a4c50")},
    "herring": {"floor": ("#8a6440", "#5e4228"), "floor_pat": "herring"},
    "marble_floor": {"floor": ("#d4d0c8", "#a8a49c"), "floor_pat": "marble"},
    "light_floor": {"floor": ("#b8966a", "#8e7048")},
    "concrete_c": {"front": ("#8a8c8e", "#5e6062"), "top": ("#d8c4a0", "#b09a74"), "logo": "#f2eee6", "shelf": "#6e7072"},
    "cab_oak": {"cab": ("#c8a87a", "#a08258"), "cab_line": "#e0c8a0", "handle": "#2a2a2c"},
    "subway": {"wall": ("#e2ded6", "#bab4a8"), "wall_pat": "subway", "blind": "#8a8a8a"},
    "panel": {"wall": ("#5a3e28", "#36261a"), "wall_pat": "panel"},
    "brick": {"wall": ("#5a3a30", "#3a2420"), "wall_pat": "brick"},
    "cream": {"wall": ("#d8cdb8", "#b8a98c"), "blind": "#8a7a62"},
    "green": {"wall": ("#26382e", "#16241c")},
    "navy": {"wall": ("#22304a", "#141c2e"), "blind": "#a8b4c8"},
    "pink": {"wall": ("#d8b4b8", "#b48e94"), "blind": "#8a6a70"},
    "frame": {"frame": "#8a6440", "board": "#1e1c1a"},
    "gold_frame": {"frame": "#c9a35a", "board": "#1e1c1a"},
    "kraft": {"board_light": True, "board2": "#d8bc8c", "frame": "#8a6a44", "accent": "#8a4a1a"},
    "minimal": {"board_light": True, "board2": "#f4f0e6", "frame": "#cfc6b4", "accent": "#a8742a"},
    "neon": {"board": "#140c1e", "accent": "#ff6ad5", "frame": "#3a1a4a", "neon": "#ff6ad5"},
}
# 咖啡機烤漆換色：(色相 0–359 或 None＝保留原本色相、飽和度倍率、飽和度加成、明度倍率、原本是深色烤漆的地方換成多亮或 None)
MACHINE_TINT = {"black": (None, 0.2, 0.0, 0.38, None), "cream_m": (38, 0.4, 0.14, 1.06, 0.84),
                "green_m": (150, 0.3, 0.42, 0.9, 0.42), "red_m": (6, 0.3, 0.5, 0.95, 0.40),
                "blue_m": (214, 0.3, 0.44, 0.9, 0.40), "pink_m": (346, 0.4, 0.2, 1.06, 0.86),
                "yellow_m": (46, 0.4, 0.36, 1.04, 0.86), "mint_m": (158, 0.4, 0.26, 1.04, 0.80)}
# 杯子圖案：(隔熱套與杯盤的圖案, 顏色)
CUP_STYLES = {"stripe": ("stripe", "#b04a3a"), "dots": ("dots", "#e8d8b8"), "brand": ("brand", "#e8c88a"),
              "hearts": ("hearts", "#e8708a"), "waves": ("waves", "#3a6a8a"), "stars": ("stars", "#e8c84a"),
              "leaf": ("leaf", "#5a8a4a")}
# POS 機的配色（螢幕、機身、立架、收據機、刷卡機與螢幕上的字色）；沒列的 key 用 POS_BASE
POS_BASE = {"bezel": "#141516", "screen": ("#f6f8fa", "#dfe6ec"), "ink": "#2a3a4a", "ink2": "#3a4a5a", "line": "#b8c4ce",
            "muted": "#5a6a7a", "muted2": "#6a7a8a", "stand": ("#2a2b2e", "#4a4c50"), "printer": ("#3a3b3e", "#1a1b1d"),
            "reader": ("#3a3b3e", "#18191b")}
POS_LOOK = {
    "pos_black": {"bezel": "#08090a", "screen": ("#1f2a34", "#121a22"), "ink": "#e6eef6", "ink2": "#c0ccd8", "line": "#3a4a58",
                  "muted": "#9aaabb", "muted2": "#8a9aaa"},
    "pos_wood": {"bezel": "#7a5634", "screen": ("#f8f2e4", "#e6dcc6"), "ink": "#4a3626", "ink2": "#5a4636", "line": "#cdbf9f",
                 "muted": "#7a6a52", "muted2": "#8a7a62", "stand": ("#5a3e26", "#8a6440"), "printer": ("#6a4a30", "#3a2616"),
                 "reader": ("#6a4a30", "#3a2616")},
    "pos_pink": {"bezel": "#c8708a", "screen": ("#fff6f8", "#fbe4ea"), "ink": "#6a3446", "ink2": "#7a4456", "line": "#e4b8c4",
                 "muted": "#9a6a7a", "muted2": "#aa7a8a", "stand": ("#a85a74", "#e8a0b4"), "printer": ("#d88aa0", "#a85a74"),
                 "reader": ("#d88aa0", "#a85a74")},
    "pos_gold": {"bezel": "#b8923a", "screen": ("#201c14", "#12100a"), "ink": "#f0d890", "ink2": "#d8c078", "line": "#5a4a24",
                 "muted": "#b89a50", "muted2": "#a88a44", "stand": ("#8a6a28", "#e8c868"), "printer": ("#d8b458", "#8a6a28"),
                 "reader": ("#d8b458", "#8a6a28")},
}


def make_remap(machine, spec):
    """某台咖啡機的烤漆換色函式 #rrggbb → #rrggbb（gfx.recolor 用）：只換這台的烤漆色——
    machine.paint_kind 是 steel 就換中性的銀灰色（不含接近白或黑的亮面與縫隙）、copper 就換銅色，
    machine.paint_extra 裡的顏色（深色顆粒烤漆）也換；錶盤、燈號、把手等其他顏色不動"""
    import colorsys
    from functools import lru_cache
    hue, s_k, s_add, v_k, dark_v = spec
    extra = set(machine.paint_extra)
    kind = machine.paint_kind

    @lru_cache(maxsize=4096)
    def remap(h):
        if len(h) != 7 or h[0] != "#":
            return h
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
        hh, s, v = colorsys.rgb_to_hsv(r, g, b)
        if h in extra:
            ns = min(1.0, s * s_k + s_add)
            nv = v * v_k if dark_v is None else dark_v * min(1.0, v / 0.24)
        elif kind == "steel" and s < 0.2 and 0.28 <= v <= 0.99:
            ns, nv = min(1.0, s * s_k + s_add), min(1.0, v * v_k)
        elif kind == "copper" and 8 <= hh * 360 <= 42 and s >= 0.3 and v >= 0.15:
            ns, nv = min(1.0, s * s_k + s_add * 0.6), min(1.0, v * v_k)
        else:
            return h
        r, g, b = colorsys.hsv_to_rgb(hh if hue is None else hue / 360, ns, nv)
        return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))
    return remap


def price_of(key):
    return ITEMS[key][2]


def stamps_of(key):
    return ITEMS[key][3]


def is_default(key):
    return DEFAULTS.get(ITEMS[key][0]) == key


def pet_collar(key):
    """其他動物的項圈款式 key（"dog_collar_bell"）→ 店貓同款的 COLLARS key（"collar_bell"）"""
    return "collar_" + key.rsplit("_", 1)[1]


def owned_keys(owned):
    """商店紀錄 owned（"decor_<key>"）→ 已擁有的款式（預設款一直擁有；舊版的座位區風格算對應的整體風格）"""
    have = {k for k in ITEMS if is_default(k) or f"decor_{k}" in owned}
    have |= {t for old, t in LEGACY_THEME.items() if f"decor_{old}" in owned}
    return have


def selection(raw, owned):
    """設定檔的 decor（可能被改過）→ 目前選用：單選欄位是 key、掛畫與植物是 key 的 list；沒買的退回預設"""
    have = owned_keys(owned)
    raw = raw if isinstance(raw, dict) else {}
    sel = {}
    if "theme" not in raw and raw.get("seating") in LEGACY_THEME:          # 舊設定檔：座位區風格當整體風格
        raw = dict(raw, theme=LEGACY_THEME[raw["seating"]])
    for slot in SINGLE:
        k = raw.get(slot)
        sel[slot] = k if k in have and ITEMS[k][0] == slot else DEFAULTS[slot]
    for slot, limit in (("paintings", MAX_PAINTINGS), ("plants", MAX_PLANTS), ("seat_plants", len(ITEMS))):
        ks = raw.get(slot)
        ks = [k for k in (ks if isinstance(ks, list) else []) if k in have and ITEMS[k][0] == slot]
        sel[slot] = list(dict.fromkeys(ks))[:limit]
    hang = [k for k in sel["plants"] if k in HANGING][:HANG_SPOTS]       # 檯面與吊盆各自的位置數也不能超過
    stand = [k for k in sel["plants"] if k not in HANGING][:STAND_SPOTS]
    sel["plants"] = [k for k in sel["plants"] if k in hang or k in stand]
    th = THEMES[sel["theme"]]                                               # 整體風格帶出來的部分（只給畫面讀，存檔時 selection 會重算）
    for part in PARTS:
        sel[part] = th[part]
    sel["light"] = th["light"] if sel["lighting"] == "lt_style" else sel["lighting"]
    return sel


def plant_spots(plants):
    """擺上的植物 → [(key, 吊盆嗎, 位置索引)]：照擺上的順序，先放偏好的位置（PLANT_HOME），被佔了換同類的第一個空位；沒空位的不畫"""
    taken, out = set(), []
    for k in plants:
        hang = k in HANGING
        home = PLANT_HOME.get(k, 0)
        i = home if (hang, home) not in taken else next(
            (j for j in range(HANG_SPOTS if hang else STAND_SPOTS) if (hang, j) not in taken), None)
        if i is not None:
            taken.add((hang, i))
            out.append((k, hang, i))
    return out


def plant_full(plants, key):
    """再擺上 key 時，同類（檯面或吊盆）的位置是不是已經滿了"""
    hang = key in HANGING
    return sum(1 for k in plants if (k in HANGING) == hang) >= (HANG_SPOTS if hang else STAND_SPOTS)


def palette(base, sel):
    """預設配色 base（shop.STORE）套上選用款式的設定"""
    pal = dict(base)
    pal.update({"cab": ("#6e4c30", "#4e3420"), "cab_line": "#8a6440", "handle": "#c9a35a"})     # 後檯櫃子的預設（暖木）
    pal.update({"floor_pat": None, "wall_pat": None, "frame": None, "neon": None, "board_light": False, "board2": "#f2ece0"})
    for slot in PARTS + ("board",):
        pal.update(LOOK.get(sel[slot], {}))
    return pal


def cup_style(sel):
    return CUP_STYLES.get(sel["cup"], (None, None))


def pos_look(sel):
    """目前選用的 POS 機配色（POS_BASE 套上選用款的設定）"""
    look = dict(POS_BASE)
    look.update(POS_LOOK.get(sel["pos"], {}))
    return look


def machine_tint(sel):
    return MACHINE_TINT.get(sel["machine"])


def collection(owned):
    """(已擁有的非預設款式數, 非預設款式總數)：圖鑑的裝潢收集"""
    extra = [k for k in ITEMS if not is_default(k)]
    have = owned_keys(owned)
    return sum(1 for k in extra if k in have), len(extra)
