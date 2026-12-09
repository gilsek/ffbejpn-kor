import json
import os

EVENT_GATE_TAG = '0xkoNP8U'
EVENT_GATE_CARRIERS = ('lEHBdOEf', '6H1R9WID', '4kA1Ne05', 'Daud71Hn', '0D9mpGUR')
GATE_TAB = '1'
WINDOW_START = '1577836800'
WINDOW_END = '1609459200'
ART = 'spd_bn_list_dummy.png'


SEAL_ART = {
    '5133': 'spd_20220822_bn_list_FFBE_crown.png',
    '5122': 'spd_20240131_bn_list_FFBE_crown_r.png',
    '5143': 'spd_20231211_bn_list_FFBE_crown.png',
    '4242': 'spd_20231211_bn_list_FFBE_crown2.png',
    '6202': 'spd_20240411_bn_list_FFBE_crown.png',
    '6203': 'spd_20221021_bn_list_FFBE_crown.png',
    '4262': 'spd_20240430_bn_list_FFBE_crown_kog.png',
    '4263': 'spd_20240411_bn_list_FFBE_crown_y.png',
    '5154': 'spd_20240419_bn_list_FFBE_crown_f.png',
    '4313': 'spd_20230131_bn_list_FFBE_crown.png',
    '4322': 'spd_20240131_bn_list_FFBE_crown.png',
    '4323': 'spd_20240111_bn_list_FFBE_crown.png',
    '4353': 'spd_20230329_bn_list_FFBE_crown.png',
    '4355': 'spd_20230329_bn_list_FFBE_crown2.png',
    '5164': 'spd_20230421_bn_list_FFBE_crown.png',
    '4364': 'spd_20230428_bn_list_FFBE_crown.png',
    '4411': 'spd_20230919_bn_list_FFBE_crown.png',
    '6372': 'spd_20231010_bn_list_FFBE_crown.png',
    '6374': 'spd_20231020_bn_list_FFBE_crown2.png',
    '6375': 'spd_20231020_bn_list_FFBE_crown.png',
    '4542': 'spd_20240430_bn_list_FFBE_crown.png',
    '4623': 'spd_20240831_bn_list_FFBE_crown.png',
    '4583': 'spd_20240630_bn_list_FFBE_crown.png',
    '6282': 'spd_20230511_bn_list_FF1_crown.png',
    '4332': 'spd_20230228_bn_list_FF2_crown1.png',
    '4333': 'spd_20230228_bn_list_FF2_crown2.png',
    '6283': 'spd_20240520_bn_list_FF2_crown.png',
    '4314': 'spd_20230131_bn_list_FF3_crown.png',
    '6284': 'spd_20240520_bn_list_FF3_crown.png',
    '4552': 'spd_20240520_bn_list_FF3_crown2.png',
    '4362': 'spd_20230428_bn_list_FF4_crown.png',
    '6313': 'spd_20230620_bn_list_FF4_crown.png',
    '4232': 'spd_20241120_bn_list_FF5_crown.png',
    '6192': 'spd_20220909_bn_list_FF5_crown.png',
    '6312': 'spd_20230620_bn_list_FF5_crown.png',
    '4203': 'spd_20240520_bn_list_FF6_crown.png',
    '4352': 'spd_20230329_bn_list_FF6_crown.png',
    '6302': 'spd_20230612_bn_list_FF6_crown.png',
    '4382': 'spd_20230630_bn_list_FF6_crown.png',
    '6343': 'spd_20230810_bn_list_FF6_crown.png',
    '4224': 'spd_20221130_bn_list_FF7_Reno_crown.png',
    '4282': 'spd_20221130_bn_list_FF7_crown.png',
    '6182': 'spd_20221130_bn_list_FF7_Sephiroth_crown.png',
    '6224': 'spd_20230919_bn_list_FF7_crown.png',
    '4343': 'spd_20230320_bn_list_FF7R_crown.png',
    '4633': 'spd_20240930_bn_list_FF7_crown.png',
    '4641': 'spd_20241031_bn_list_CCFF7_crown.png',
    '4672': 'spd_20241227_bn_list_FF7_crown.png',
    '4293': 'spd_20230919_bn_list_FF8_crown.png',
    '6234': 'spd_20230111_bn_list_FF8_crown.png',
    '6262': 'spd_20230310_bn_list_FF9_crown.png',
    '4713': 'spd_20250228_bn_list_FF9_crown.png',
    '5163': 'spd_20230421_bn_list_FF10_crown.png',
    '4363': 'spd_20230428_bn_list_FF10_crown.png',
    '6402': 'spd_20231220_bn_list_FF10_crown.png',
    '4663': 'spd_20241130_bn_list_FF10_crown.png',
    '4272': 'spd_20240111_bn_list_FF11_crown.png',
    '6303': 'spd_20230612_bn_list_FF12_crown.png',
    '6422': 'spd_20240209_bn_list_FF12_crown.png',
    '6274': 'spd_20230410_bn_list_FF13_crown.png',
    '4393': 'spd_20230731_bn_list_FF15_crown.png',
    '4693': 'spd_20250131_bn_list_FF16_crown.png',
    '4632': 'spd_20240930_bn_list_FFT_crown.png',
    '6243': 'spd_20230210_bn_list_FF0_crown.png',
    '4622': 'spd_20240831_bn_list_FF0_crown.png',
    '6285': 'spd_20230511_bn_list_FF_tansaku.png',
    '4181': 'spd_20220531_bn_list_FF4_02.png',
    '4041': 'spd_20230630_bn_list_FF6_crown.png',
    '4161': 'spd_20230421_bn_list_FF10_crown.png',
    '6152': 'spd_20230428_bn_list_FF10_crown.png',
    '4151': 'spd_20220228_bn_list_FF12_02.png',
    '4342': 'spd_20230320_bn_list_WOTV_crown.png',
    '4722': 'spd_20250319_bn_list_WOTV_crown.png',
    '6293': 'spd_20230519_bn_list_dai_crown.png',
    '4372': 'spd_20230531_bn_list_dai_crown.png',
    '4373': 'spd_20230531_bn_list_dai_crown2.png',
    '6215': 'spd_20240219_bn_list_ROTO_crown.png',
    '4302': 'spd_20221220_bn_list_seiken_crown1.png',
    '4303': 'spd_20221220_bn_list_seiken_crown2.png',
    '4304': 'spd_20221220_bn_list_seiken_crown3.png',
    '4653': 'spd_20241120_bn_list_LoM_crown.png',
    '4212': 'spd_20220711_bn_list_xeno_crown.png',
    '4213': 'spd_20220711_bn_list_xeno_crown02.png',
    '6391': 'spd_20231120_bn_list_xeno_crown.png',
    '4451': 'spd_20231130_bn_list_xeno_crown.png',
    '4702': 'spd_20250220_bn_list_xeno_crown.png',
    '4402': 'spd_20230831_bn_list_FA_crown.png',
    '4403': 'spd_20230831_bn_list_FA_crown2.png',
    '6362': 'spd_20230911_bn_list_FA_crown.png',
    '6201': 'spd_20221122_bn_list_FFBE_vision.png',
    '4354': 'spd_20230329_bn_list_FFBE_vision.png',
    '6371': 'spd_20231010_bn_list_FFBE_vision.png',
    '6191': 'spd_20221122_bn_list_FF5_vision.png',
    '4223': 'spd_20221130_bn_list_FF7_Reno_vison.png',
    '6181': 'spd_20240329_bn_list_FF7RI_vision.png',
    '6221': 'spd_20240318_bn_list_CCFF7R_vision.png',
    '6231': 'spd_20230111_bn_list_FF8_vision.png',
    '5134': 'spd_20221122_bn_list_FF12_vision.png',
    '6271': 'spd_20230410_bn_list_FF13_vision.png',
    '4412': 'spd_20230920_bn_list_FF14_vision.png',
    '6321': 'spd_20230710_bn_list_FFT_vision.png',
    '6241': 'spd_20230210_bn_list_FF0_vision.png',
    '4261': 'spd_20221031_bn_list_FFBE_weapon.png',
    '5152': 'spd_20230120_bn_list_FFBE_weapon1.png',
    '5153': 'spd_20230120_bn_list_FFBE_weapon2.png',
    '4321': 'spd_20230217_bn_list_FFBE_weapon.png',
    '5162': 'spd_20230421_bn_list_FFBE_weapon.png',
    '4361': 'spd_20230428_bn_list_FFBE_weapon1.png',
    '6351': 'spd_20230821_bn_list_FFBE_weapon.png',
    '4365': 'spd_20230428_bn_list_FFBE_weapon2.png',
    '6451': 'spd_20240510_bn_list_FFBE_weapon.png',
    '4563': 'spd_20240531_bn_list_FFBE_weapon.png',
    '4612': 'spd_20240819_bn_list_weapon.png',
    '6492': 'spd_20240920_bn_list_weapon.png',
    '6491': 'spd_20240911_bn_list_weapon.png',
    '4732': 'spd_20250331_bn_list_FFBE_weapon.png',
    '4431': 'spd_20231031_bn_list_FFBE_weapon.png',
    '6452': 'spd_20240510_bn_list_FFBE_weapon2.png',
    '6511': 'spd_20241111_bn_list_weapon.png',
    '6281': 'spd_20230511_bn_list_weapon.png',
    '4512': 'spd_20240310_bn_list_FF2_weapon.png',
    '6551': 'spd_20250210_bn_list_FF4_weapon.png',
    '4692': 'spd_20250131_bn_list_FF4_rensen.png',
    '6301': 'spd_20230612_bn_list_FF6_weapon.png',
    '6311': 'spd_20230620_bn_list_FF6_weapon.png',
    '6461': 'spd_20240610_bn_list_FF6_weapon.png',
    '4281': 'spd_20221130_bn_list_CCFF7R_weapon.png',
    '6222': 'spd_20221209_bn_list_CCFF7R_weapon1.png',
    '4521': 'spd_20240329_bn_list_FF7_weapon.png',
    '6223': 'spd_20221209_bn_list_CCFF7R_weapon2.png',
    '4522': 'spd_20240329_bn_list_FF7_weapon2.png',
    '6431': 'spd_20240318_bn_list_FF7_weapon.png',
    '6542': 'spd_20250110_bn_list_FF7_weapon.png',
    '4671': 'spd_20241227_bn_list_FF7_weapon.png',
    '4291': 'spd_20221228_bn_list_FF8_weapon.png',
    '6232': 'spd_20230111_bn_list_FF8_weapon1.png',
    '6233': 'spd_20230111_bn_list_FF8_weapon2.png',
    '4662': 'spd_20241130_bn_list_FF8_weapon.png',
    '4331': 'spd_20230228_bn_list_FF9_weapon.png',
    '6261': 'spd_20230310_bn_list_FF9_weapon.png',
    '6561': 'spd_20250310_bn_list_FF9_weapon.png',
    '4712': 'spd_20250228_bn_list_FF9_weapon.png',
    '4582': 'spd_20240630_bn_list_FF10_weapon.png',
    '6401': 'spd_20231220_bn_list_FF10_weapon.png',
    '6471': 'spd_20240710_bn_list_FF10_weapon.png',
    '4271': 'spd_20221110_bn_list_FF11_weapon.png',
    '4493': 'spd_20240131_bn_list_FF12_weapon.png',
    '6421': 'spd_20240209_bn_list_FF12_weapon.png',
    '4351': 'spd_20230329_bn_list_FF13_weapon.png',
    '6272': 'spd_20230410_bn_list_FF13_weapon1.png',
    '6273': 'spd_20230410_bn_list_FF13_weapon2.png',
    '6501': 'spd_20241011_bn_list_FF13_weapon.png',
    '6502': 'spd_20241011_bn_list_FF13_weapon2.png',
    '4391': 'spd_20230731_bn_list_FF15_weapon.png',
    '6341': 'spd_20230810_bn_list_FF15_weapon.png',
    '4392': 'spd_20230731_bn_list_FF15_weapon2.png',
    '6342': 'spd_20230810_bn_list_FF15_weapon2.png',
    '6481': 'spd_20240809_bn_list_FF15_weapon.png',
    '4602': 'spd_20240731_bn_list_FF15_weapon.png',
    '4532': 'spd_20240411_bn_list_FF16_weapon.png',
    '4381': 'spd_20230630_bn_list_FFT_weapon.png',
    '6322': 'spd_20230710_bn_list_FFT_weapon.png',
    '6325': 'spd_20230710_bn_list_FFT_weapon2.png',
    '4311': 'spd_20230131_bn_list_FF0_weapon.png',
    '6242': 'spd_20230210_bn_list_FF0_weapon.png',
    '6141': 'spd_20220310_bn_list_FF12_02.png',
    '4341': 'spd_20230320_bn_list_WOTV_weapon.png',
    '4591': 'spd_20240719_bn_list_WOTV_weapon.png',
    '4721': 'spd_20250319_bn_list_WOTV_weapon.png',
    '6212': 'spd_20221120_bn_list_ROTO_weapon1.png',
    '6213': 'spd_20221120_bn_list_ROTO_weapon2.png',
    '4501': 'spd_20240228_bn_list_ROTO_weapon.png',
    '6291': 'spd_20230519_bn_list_dai_weapon2.png',
    '6292': 'spd_20230519_bn_list_dai_weapon.png',
    '4371': 'spd_20230531_bn_list_dai_weapon.png',
    '4375': 'spd_20230531_bn_list_dai_weapon2.png',
    '4301': 'spd_20221220_bn_list_LoM_weapon.png',
    '6331': 'spd_20230720_bn_list_seiken_weapon.png',
    '6332': 'spd_20230720_bn_list_seiken_weapon2.png',
    '4652': 'spd_20241120_bn_list_VoM_weapon.png',
    '4482': 'spd_20240111_bn_list_saga_weapon.png',
    '4483': 'spd_20240111_bn_list_saga_weapon2.png',
    '6411': 'spd_20240119_bn_list_saga_weapon.png',
    '4572': 'spd_20240620_bn_list_SO2_weapon.png',
    '6381': 'spd_20231031_bn_list_PE_weapon.png',
    '4701': 'spd_20250220_bn_list_xeno_weapon.png',
    '4401': 'spd_20230831_bn_list_FA_weapon.png',
    '6361': 'spd_20230911_bn_list_FA_weapon.png',
    '6532': 'spd_20241227_bn_list_papuwa_weapon.png',
    '4682': 'spd_20250120_bn_list_guruguru_weapon.png',
    '845': 'spd_20221130_bn_list_FFBE.png',
    '725': 'spd_20230120_bn_list_FFBE_reprint2.png',
    '3040': 'spd_20230421_bn_list_FFBE.png',
    '833': 'spd_20241011_bn_list_FFBE_reprint.png',
    '855': 'spd_20241111_bn_list_FFBE_reprint.png',
    '872': 'spd_20250110_bn_list_FFBE_reprint.png',
    '5101': 'spd_20221130_bn_list_FFBE.png',
    '5156': 'spd_20230120_bn_list_FFBE_reprint2.png',
    '5161': 'spd_20230421_bn_list_FFBE.png',
    '5171': 'spd_20241011_bn_list_FFBE_reprint.png',
    '5181': 'spd_20241111_bn_list_FFBE_reprint.png',
    '5191': 'spd_20241220_bn_list_FFBE_01.png',
    '5201': 'spd_20250110_bn_list_FFBE_reprint.png',
    '5211': 'spd_20250210_bn_list_FFBE_reprint.png',
    '5231': 'spd_20250319_bn_list_FFBE_reprint.png',
    '5221': 'spd_20250411_bn_list_FFBE_reprint.png',
    '5241': 'spd_20250515_bn_list_FFBE_reprint.png',
    '5261': 'spd_20250616_bn_list_FFBE_reprint.png',
    '5281': 'spd_20250715_bn_list_FFBE_reprint.png',
    '5291': 'spd_20250815_bn_list_FFBE_reprint.png',
    '785': 'spd_20250210_bn_list_FFBE_reprint.png',
    '3063': 'spd_20250319_bn_list_FFBE_reprint.png',
    '729': 'spd_20250411_bn_list_FFBE_reprint.png',
    '746': 'spd_20250515_bn_list_FFBE_reprint.png',
    '760': 'spd_20250616_bn_list_FFBE_reprint.png',
    '849': 'spd_20250715_bn_list_FFBE_reprint.png',
    '733': 'spd_20250815_bn_list_FFBE_reprint.png',
    '4492': 'spd_20240131_bn_list_evolve.png',
    '4461': 'spd_20231211_bn_list_evolve2.png',
    '6218': 'spd_20240219_bn_list_evolve.png',
    '4462': 'spd_20231211_bn_list_evolve.png',
    '4422': 'spd_20230930_bn_list_evolve_FF7R.png',
    '4421': 'spd_20230930_bn_list_evolve_FFBE.png',
    '4471': 'spd_20240111_bn_list_ffbe_evolve.png',
    '4491': 'spd_20240131_bn_list_evolve_FF12.png',
    '4511': 'spd_20240310_bn_list_evolve_FF2.png',
    '6432': 'spd_20240318_bn_list_evolve_FF7RB.png',
    '4531': 'spd_20240411_bn_list_evolve_FF16.png',
    '4541': 'spd_20240430_bn_list_FFBE_evolve.png',
    '4551': 'spd_20240520_bn_list_FF3_evolve.png',
    '4561': 'spd_20240531_bn_list_FF6_evolve.png',
    '4562': 'spd_20240630_bn_list_FFBE_evolve.png',
    '4581': 'spd_20240630_bn_list_FF10_evolve.png',
    '4601': 'spd_20240731_bn_list_FF15_evolve.png',
    '4611': 'spd_20240819_bn_list_evolve.png',
    '4621': 'spd_20240831_bn_list_evolve.png',
    '4631': 'spd_20240930_bn_list_evolve.png',
    '4661': 'spd_20241130_bn_list_FF8_evolve.png',
    '4691': 'spd_20250131_bn_list_FF4_evolve.png',
    '4711': 'spd_20250228_bn_list_FF9_evolve.png',
    '4731': 'spd_20250331_bn_list_FFBE_evolve.png',
    '4741': 'spd_20250430_bn_list_FFBE_evolve.png',
    '4751': 'spd_20250515_bn_list_FF5_evolve.png',
    '6581': 'spd_20250616_bn_list_FFBE_evolve.png',
    '4763': 'spd_20250710_bn_list_FFT_evolve.png',
}


SEAL_TABS = {
    0: {'name': 'Story', 'rule': '10004', 'item': '500000004', 'enabled': True, 'areas': (
        {'slot': '40001', 'area': '5101', 'dungeon': '510101', 'mission': '51010001', 'sibling': '', 'name': '或る人形の記録'},
        {'slot': '40002', 'area': '5156', 'dungeon': '515601', 'mission': '51560001', 'sibling': '', 'name': '集められし者たち'},
        {'slot': '40003', 'area': '5161', 'dungeon': '516101', 'mission': '51610001', 'sibling': '', 'name': '混沌の起源-DARK VISIONS-'},
        {'slot': '40004', 'area': '5171', 'dungeon': '517101', 'mission': '51710001', 'sibling': '', 'name': '皇都仇討ち道中'},
        {'slot': '40005', 'area': '5181', 'dungeon': '518101', 'mission': '51810001', 'sibling': '', 'name': '残照'},
        {'slot': '40006', 'area': '5191', 'dungeon': '519101', 'mission': '51910001', 'sibling': '', 'name': '黒き獣と新たなる闘星'},
        {'slot': '40007', 'area': '5201', 'dungeon': '520101', 'mission': '52010001', 'sibling': '', 'name': '白百合のブーケ'},
        {'slot': '40008', 'area': '5211', 'dungeon': '521101', 'mission': '52110001', 'sibling': '', 'name': 'グランシェルト武勲詩'},
        {'slot': '40009', 'area': '5231', 'dungeon': '523101', 'mission': '52310001', 'sibling': '', 'name': 'FUNDAMENTAL FORCES'},
        {'slot': '40010', 'area': '5221', 'dungeon': '522101', 'mission': '52210001', 'sibling': '', 'name': '時を超えた約束'},
        {'slot': '40011', 'area': '5241', 'dungeon': '524101', 'mission': '52410001', 'sibling': '', 'name': '秩序の守護者'},
        {'slot': '40012', 'area': '5261', 'dungeon': '526101', 'mission': '52610001', 'sibling': '', 'name': '白き賢者と魔法の杖'},
        {'slot': '40013', 'area': '5281', 'dungeon': '528101', 'mission': '52810001', 'sibling': '', 'name': '結束の星'},
        {'slot': '40014', 'area': '5291', 'dungeon': '529101', 'mission': '52910001', 'sibling': '', 'name': '復讐の時、来たる'},
    )},
    1: {'name': 'Units', 'rule': '10002', 'item': '500000002', 'enabled': True, 'areas': (
        {'slot': '20001', 'area': '6201', 'dungeon': '620101', 'mission': '62010101', 'sibling': '', 'name': '新型魔導兵器演習'},
        {'slot': '20002', 'area': '4354', 'dungeon': '435401', 'mission': '43540101', 'sibling': '', 'name': 'かつてグランシェルトを守った戦士'},
        {'slot': '20003', 'area': '6371', 'dungeon': '637101', 'mission': '63710101', 'sibling': '', 'name': '大海原の覇者'},
        {'slot': '20501', 'area': '6191', 'dungeon': '619101', 'mission': '61910101', 'sibling': '', 'name': '無を求める暗黒魔道士'},
        {'slot': '20701', 'area': '4223', 'dungeon': '422301', 'mission': '42230101', 'sibling': '', 'name': '機械塔の決戦'},
        {'slot': '20702', 'area': '6181', 'dungeon': '618101', 'mission': '61810101', 'sibling': '', 'name': '究極マテリア奪取'},
        {'slot': '20703', 'area': '6221', 'dungeon': '622101', 'mission': '62210101', 'sibling': '', 'name': '史上最年少のタークス'},
        {'slot': '20801', 'area': '6231', 'dungeon': '623101', 'mission': '62310101', 'sibling': '', 'name': '憎悪に支配されし魔女'},
        {'slot': '21201', 'area': '5134', 'dungeon': '513401', 'mission': '51340101', 'sibling': '', 'name': '自由の空を選びしヴィエラ'},
        {'slot': '21301', 'area': '6271', 'dungeon': '627101', 'mission': '62710101', 'sibling': '', 'name': '人による聖府を願う者'},
        {'slot': '21401', 'area': '4412', 'dungeon': '441201', 'mission': '44120101', 'sibling': '', 'name': '極ティターニア討滅戦'},
        {'slot': '21701', 'area': '6321', 'dungeon': '632101', 'mission': '63210101', 'sibling': '', 'name': '血統への固執'},
        {'slot': '21801', 'area': '6241', 'dungeon': '624101', 'mission': '62410101', 'sibling': '', 'name': '皇国の裏切り'},
    )},
    2: {'name': 'Awakening', 'rule': '10005', 'item': '500000005', 'enabled': True, 'areas': (
        {'slot': '50101', 'area': '4492', 'dungeon': '449201', 'mission': '44920101', 'sibling': '', 'name': '灼熱の荒ぶる力'},
        {'slot': '50102', 'area': '4461', 'dungeon': '446101', 'mission': '44610101', 'sibling': '', 'name': '閃耀の烈しき力'},
        {'slot': '50201', 'area': '6218', 'dungeon': '621801', 'mission': '62180101', 'sibling': '', 'name': '霹靂の轟く力'},
        {'slot': '50202', 'area': '4462', 'dungeon': '446201', 'mission': '44620101', 'sibling': '', 'name': '漆黒の猛き力'},
        {'slot': '50301', 'area': '4422', 'dungeon': '442201', 'mission': '44220101', 'sibling': '', 'name': 'VS ルーファウス神羅戦'},
        {'slot': '50302', 'area': '4421', 'dungeon': '442101', 'mission': '44210101', 'sibling': '', 'name': '「光」を奪いし者'},
        {'slot': '50303', 'area': '4471', 'dungeon': '447101', 'mission': '44710101', 'sibling': '', 'name': '神を模した巨大兵器'},
        {'slot': '50304', 'area': '4491', 'dungeon': '449101', 'mission': '44910101', 'sibling': '', 'name': '遺跡を護りし人造竜'},
        {'slot': '50305', 'area': '4511', 'dungeon': '451101', 'mission': '45110101', 'sibling': '', 'name': '闘技会の魔獣'},
        {'slot': '50306', 'area': '6432', 'dungeon': '643201', 'mission': '64320101', 'sibling': '', 'name': 'ミスリルマインの巨人'},
        {'slot': '50307', 'area': '4531', 'dungeon': '453101', 'mission': '45310101', 'sibling': '', 'name': '風のドミナント'},
        {'slot': '50308', 'area': '4541', 'dungeon': '454101', 'mission': '45410101', 'sibling': '', 'name': '裏切りの議長'},
        {'slot': '50309', 'area': '4551', 'dungeon': '455101', 'mission': '45510101', 'sibling': '', 'name': '暗黒の力を守護する者'},
        {'slot': '50310', 'area': '4561', 'dungeon': '456101', 'mission': '45610101', 'sibling': '', 'name': '未来を守る戦い'},
        {'slot': '50311', 'area': '4562', 'dungeon': '456201', 'mission': '45620101', 'sibling': '', 'name': '帝国最強の剣士'},
        {'slot': '50312', 'area': '4581', 'dungeon': '458101', 'mission': '45810101', 'sibling': '', 'name': 'アルベドの機械兵器'},
        {'slot': '50313', 'area': '4601', 'dungeon': '460101', 'mission': '46010101', 'sibling': '', 'name': '立ちはだかる炎神'},
        {'slot': '50314', 'area': '4611', 'dungeon': '461101', 'mission': '46110101', 'sibling': '', 'name': '鬼の裔を名乗りし暴将'},
        {'slot': '50315', 'area': '4621', 'dungeon': '462101', 'mission': '46210101', 'sibling': '', 'name': 'エル＝マグナの最精鋭'},
        {'slot': '50316', 'area': '4631', 'dungeon': '463101', 'mission': '46310101', 'sibling': '', 'name': '下界への追放'},
        {'slot': '50317', 'area': '4661', 'dungeon': '466101', 'mission': '46610101', 'sibling': '', 'name': 'セントラ大脱出'},
        {'slot': '50318', 'area': '4691', 'dungeon': '469101', 'mission': '46910101', 'sibling': '', 'name': '巨人の心臓部'},
        {'slot': '50319', 'area': '4711', 'dungeon': '471101', 'mission': '47110101', 'sibling': '', 'name': '地下道に巣くう魔物'},
        {'slot': '50320', 'area': '4731', 'dungeon': '473101', 'mission': '47310101', 'sibling': '', 'name': '吹き荒れる混沌の猛風'},
        {'slot': '50321', 'area': '4741', 'dungeon': '474101', 'mission': '47410101', 'sibling': '', 'name': '六盟傑を率いし英雄'},
        {'slot': '50322', 'area': '4751', 'dungeon': '475101', 'mission': '47510101', 'sibling': '', 'name': '異次元に引きずりこむ魔物'},
        {'slot': '50323', 'area': '6581', 'dungeon': '658101', 'mission': '65810101', 'sibling': '', 'name': '虚無の渦を守る少女'},
        {'slot': '50324', 'area': '4763', 'dungeon': '476301', 'mission': '47630101', 'sibling': '', 'name': '恐怖の不浄王'},
    )},
    3: {'name': 'Equipment', 'rule': '10003', 'item': '500000003', 'enabled': True, 'areas': (
        {'slot': '30001', 'area': '4261', 'dungeon': '426101', 'mission': '42610101', 'sibling': '', 'name': '黒気と緋炎の激突'},
        {'slot': '30002', 'area': '5152', 'dungeon': '515201', 'mission': '51520101', 'sibling': '', 'name': '竜王の介入'},
        {'slot': '30003', 'area': '5153', 'dungeon': '515301', 'mission': '51530101', 'sibling': '', 'name': '幻魔導の巨大兵器'},
        {'slot': '30004', 'area': '4321', 'dungeon': '432101', 'mission': '43210101', 'sibling': '', 'name': '荒ぶる海原の主'},
        {'slot': '30005', 'area': '5162', 'dungeon': '516201', 'mission': '51620101', 'sibling': '', 'name': '謎多き異形の幻獣'},
        {'slot': '30006', 'area': '4361', 'dungeon': '436101', 'mission': '43610101', 'sibling': '', 'name': 'カーバンクルの力宿る宝玉の杖'},
        {'slot': '30007', 'area': '6351', 'dungeon': '635101', 'mission': '63510101', 'sibling': '', 'name': '幻の巨鳥'},
        {'slot': '30008', 'area': '4365', 'dungeon': '436501', 'mission': '43650101', 'sibling': '', 'name': 'シヴァの力宿る冷たき刃'},
        {'slot': '30009', 'area': '6451', 'dungeon': '645101', 'mission': '64510101', 'sibling': '', 'name': '純粋なる破壊者'},
        {'slot': '30010', 'area': '4563', 'dungeon': '456301', 'mission': '45630101', 'sibling': '', 'name': '心の明るさを奪うキーパー'},
        {'slot': '30011', 'area': '4612', 'dungeon': '461201', 'mission': '46120101', 'sibling': '', 'name': '光に死をもたらす者'},
        {'slot': '30012', 'area': '6492', 'dungeon': '649201', 'mission': '64920101', 'sibling': '', 'name': '王の召喚せし幻獣たち'},
        {'slot': '30013', 'area': '6491', 'dungeon': '649101', 'mission': '64910101', 'sibling': '', 'name': 'エル＝マグナ王降臨'},
        {'slot': '30014', 'area': '4732', 'dungeon': '473201', 'mission': '47320101', 'sibling': '', 'name': '立ち塞がる最愛の敵'},
        {'slot': '30015', 'area': '4431', 'dungeon': '443101', 'mission': '44310101', 'sibling': '', 'name': '法則の破壊者'},
        {'slot': '30016', 'area': '6452', 'dungeon': '645201', 'mission': '64520101', 'sibling': '', 'name': '復活のオメガ'},
        {'slot': '30017', 'area': '6511', 'dungeon': '651101', 'mission': '65110101', 'sibling': '', 'name': '解放されし聖王の力'},
        {'slot': '30201', 'area': '6281', 'dungeon': '628101', 'mission': '62810101', 'sibling': '', 'name': '町を占拠する帝国士官'},
        {'slot': '30202', 'area': '4512', 'dungeon': '451201', 'mission': '45120101', 'sibling': '', 'name': '偽りの王女'},
        {'slot': '30401', 'area': '6551', 'dungeon': '655101', 'mission': '65510101', 'sibling': '', 'name': '恐ろしき王女'},
        {'slot': '30402', 'area': '4692', 'dungeon': '469201', 'mission': '46920101', 'sibling': '', 'name': '再戦！ゴルベーザ四天王！'},
        {'slot': '30601', 'area': '6301', 'dungeon': '630101', 'mission': '63010101', 'sibling': '', 'name': '壁中より襲来する魔導アーマー'},
        {'slot': '30602', 'area': '6311', 'dungeon': '631101', 'mission': '63110101', 'sibling': '', 'name': '墓に眠る地獄の騎士'},
        {'slot': '30603', 'area': '6461', 'dungeon': '646101', 'mission': '64610101', 'sibling': '', 'name': '時の彼方に忘れ去られし者'},
        {'slot': '30701', 'area': '4281', 'dungeon': '428101', 'mission': '42810101', 'sibling': '', 'name': '誇りを失った姿'},
        {'slot': '30702', 'area': '6222', 'dungeon': '622201', 'mission': '62220101', 'sibling': '', 'name': '進みゆく劣化'},
        {'slot': '30703', 'area': '4521', 'dungeon': '452101', 'mission': '45210101', 'sibling': '', 'name': '異形の実験体'},
        {'slot': '30704', 'area': '6223', 'dungeon': '622301', 'mission': '62230101', 'sibling': '', 'name': 'ソルジャー・クラス1st同士の戦い'},
        {'slot': '30705', 'area': '4522', 'dungeon': '452201', 'mission': '45220101', 'sibling': '', 'name': '漆黒の闇ネロ'},
        {'slot': '30706', 'area': '6431', 'dungeon': '643101', 'mission': '64310101', 'sibling': '', 'name': '白紙の未来のために'},
        {'slot': '30707', 'area': '6542', 'dungeon': '654201', 'mission': '65420101', 'sibling': '', 'name': '棺に眠る混沌の獣'},
        {'slot': '30708', 'area': '4671', 'dungeon': '467101', 'mission': '46710101', 'sibling': '', 'name': 'ソルジャーたちの誇り'},
        {'slot': '30801', 'area': '4291', 'dungeon': '429101', 'mission': '42910101', 'sibling': '', 'name': '追跡する多脚兵器'},
        {'slot': '30802', 'area': '6232', 'dungeon': '623201', 'mission': '62320101', 'sibling': '', 'name': 'トンベリを統べし王'},
        {'slot': '30803', 'area': '6233', 'dungeon': '623301', 'mission': '62330101', 'sibling': '', 'name': '未来の魔女に仕えし竜'},
        {'slot': '30804', 'area': '4662', 'dungeon': '466201', 'mission': '46620101', 'sibling': '', 'name': '解放された欲望の魔女'},
        {'slot': '30901', 'area': '4331', 'dungeon': '433101', 'mission': '43310101', 'sibling': '', 'name': '力を抽出する防衛システム'},
        {'slot': '30902', 'area': '6261', 'dungeon': '626101', 'mission': '62610101', 'sibling': '', 'name': 'リンドブルム狩猟祭'},
        {'slot': '30903', 'area': '6561', 'dungeon': '656101', 'mission': '65610101', 'sibling': '', 'name': '巨大な翼もつ神竜'},
        {'slot': '30904', 'area': '4712', 'dungeon': '471201', 'mission': '47120101', 'sibling': '', 'name': '破滅への使者'},
        {'slot': '31001', 'area': '4582', 'dungeon': '458201', 'mission': '45820101', 'sibling': '', 'name': '立ちはだかる守護竜'},
        {'slot': '31002', 'area': '6401', 'dungeon': '640101', 'mission': '64010101', 'sibling': '', 'name': '凄腕の剣客'},
        {'slot': '31003', 'area': '6471', 'dungeon': '647101', 'mission': '64710101', 'sibling': '', 'name': 'まやかしの希望'},
        {'slot': '31101', 'area': '4271', 'dungeon': '427101', 'mission': '42710101', 'sibling': '', 'name': 'ジラート１万年の夢'},
        {'slot': '31201', 'area': '4493', 'dungeon': '449301', 'mission': '44930101', 'sibling': '', 'name': '神に背きし皇帝'},
        {'slot': '31202', 'area': '6421', 'dungeon': '642101', 'mission': '64210101', 'sibling': '', 'name': '天陽の繭を目指して'},
        {'slot': '31301', 'area': '4351', 'dungeon': '435101', 'mission': '43510101', 'sibling': '', 'name': '聖府軍の機械兵器'},
        {'slot': '31302', 'area': '6272', 'dungeon': '627201', 'mission': '62720101', 'sibling': '', 'name': 'はざまに眠る二匹の獣'},
        {'slot': '31303', 'area': '6273', 'dungeon': '627301', 'mission': '62730101', 'sibling': '', 'name': '使命に挑む意志'},
        {'slot': '31304', 'area': '6501', 'dungeon': '650101', 'mission': '65010101', 'sibling': '', 'name': 'ヲルバ郷へ続く塔'},
        {'slot': '31305', 'area': '6502', 'dungeon': '650201', 'mission': '65020101', 'sibling': '', 'name': 'コクーンに君臨するファルシの王'},
        {'slot': '31501', 'area': '4391', 'dungeon': '439101', 'mission': '43910101', 'sibling': '', 'name': '星の病に憑かれた隠れし王'},
        {'slot': '31503', 'area': '6341', 'dungeon': '634101', 'mission': '63410101', 'sibling': '', 'name': '星の病に憑かれた荒々しき王'},
        {'slot': '31511', 'area': '4392', 'dungeon': '439201', 'mission': '43920101', 'sibling': '', 'name': '王都にはびこるシガイたち'},
        {'slot': '31512', 'area': '6342', 'dungeon': '634201', 'mission': '63420101', 'sibling': '', 'name': '星の病に憑かれた初代王'},
        {'slot': '31513', 'area': '6481', 'dungeon': '648101', 'mission': '64810101', 'sibling': '', 'name': '遺跡を飛び回る怪鳥'},
        {'slot': '31514', 'area': '4602', 'dungeon': '460201', 'mission': '46020101', 'sibling': '', 'name': '神話の時代の古代兵器'},
        {'slot': '31601', 'area': '4532', 'dungeon': '453201', 'mission': '45320101', 'sibling': '', 'name': '召喚獣ガルーダ'},
        {'slot': '31701', 'area': '4381', 'dungeon': '438101', 'mission': '43810101', 'sibling': '', 'name': '恐ろしき異端審問官'},
        {'slot': '31702', 'area': '6322', 'dungeon': '632201', 'mission': '63220101', 'sibling': '', 'name': '"大義"の犠牲者を救うために'},
        {'slot': '31703', 'area': '6325', 'dungeon': '632501', 'mission': '63250101', 'sibling': '', 'name': '愛にすべてを'},
        {'slot': '31801', 'area': '4311', 'dungeon': '431101', 'mission': '43110101', 'sibling': '', 'name': '城壁のごとき巨体もつ軍神'},
        {'slot': '31802', 'area': '6242', 'dungeon': '624201', 'mission': '62420101', 'sibling': '', 'name': '休戦下の作戦'},
        {'slot': '6', 'area': '6141', 'dungeon': '614101', 'mission': '61410101', 'sibling': '', 'name': '復讐のジャッジマスター'},
        {'slot': '85', 'area': '4341', 'dungeon': '434101', 'mission': '43410101', 'sibling': '', 'name': '牡鹿の王'},
        {'slot': '86', 'area': '4591', 'dungeon': '459101', 'mission': '45910101', 'sibling': '', 'name': '本当の強さを求めて'},
        {'slot': '87', 'area': '4721', 'dungeon': '472101', 'mission': '47210101', 'sibling': '', 'name': '灰の月拳'},
        {'slot': '20', 'area': '6212', 'dungeon': '621201', 'mission': '62120101', 'sibling': '', 'name': '獣王の最期'},
        {'slot': '30', 'area': '6213', 'dungeon': '621301', 'mission': '62130101', 'sibling': '', 'name': 'ジャガン襲来！'},
        {'slot': '120', 'area': '4501', 'dungeon': '450101', 'mission': '45010101', 'sibling': '', 'name': '愛と勇気の奇跡'},
        {'slot': '15', 'area': '6291', 'dungeon': '629101', 'mission': '62910101', 'sibling': '', 'name': '陸戦騎ラーハルト推参！！'},
        {'slot': '14', 'area': '6292', 'dungeon': '629201', 'mission': '62920101', 'sibling': '', 'name': '死を超えた決着戦'},
        {'slot': '16', 'area': '4371', 'dungeon': '437101', 'mission': '43710101', 'sibling': '', 'name': '魔界最強の男'},
        {'slot': '27', 'area': '4375', 'dungeon': '437501', 'mission': '43750101', 'sibling': '', 'name': '魔界の神'},
        {'slot': '200', 'area': '4301', 'dungeon': '430101', 'mission': '43010101', 'sibling': '', 'name': 'ホワイトパール'},
        {'slot': '190', 'area': '6331', 'dungeon': '633101', 'mission': '63310101', 'sibling': '', 'name': '死者の魂を欲する妖魔'},
        {'slot': '180', 'area': '6332', 'dungeon': '633201', 'mission': '63320101', 'sibling': '', 'name': '蘇りし空中要塞'},
        {'slot': '100', 'area': '4652', 'dungeon': '465201', 'mission': '46520101', 'sibling': '', 'name': '社に吹き荒れる暴風'},
        {'slot': '9', 'area': '4482', 'dungeon': '448201', 'mission': '44820101', 'sibling': '', 'name': '天空の覇者、魔龍公'},
        {'slot': '12', 'area': '4483', 'dungeon': '448301', 'mission': '44830101', 'sibling': '', 'name': '火を司る四天王'},
        {'slot': '11', 'area': '6411', 'dungeon': '641101', 'mission': '64110101', 'sibling': '', 'name': '氷のメガリスでの悲劇'},
        {'slot': '110', 'area': '4572', 'dungeon': '457201', 'mission': '45720101', 'sibling': '', 'name': '十賢者の脅威'},
        {'slot': '7', 'area': '6381', 'dungeon': '638101', 'mission': '63810101', 'sibling': '', 'name': '究極生命体誕生'},
        {'slot': '90', 'area': '4701', 'dungeon': '470101', 'mission': '47010101', 'sibling': '', 'name': '人機融合ギア\u3000アハツェン'},
        {'slot': '14', 'area': '4401', 'dungeon': '440101', 'mission': '44010101', 'sibling': '', 'name': '破壊の右腕'},
        {'slot': '13', 'area': '6361', 'dungeon': '636101', 'mission': '63610101', 'sibling': '', 'name': 'ブリッグズを守護する巨漢'},
        {'slot': '110', 'area': '6532', 'dungeon': '653201', 'mission': '65320101', 'sibling': '', 'name': 'パプワ島  秋の大決戦'},
        {'slot': '60', 'area': '4682', 'dungeon': '468201', 'mission': '46820101', 'sibling': '', 'name': '地獄の大公'},
    )},
    4: {'name': 'Enhancement', 'rule': '10001', 'item': '500000001', 'enabled': True, 'areas': (
        {'slot': '10001', 'area': '5133', 'dungeon': '513301', 'mission': '51330101', 'sibling': '', 'name': '戦いの果ての友情'},
        {'slot': '10002', 'area': '5122', 'dungeon': '512201', 'mission': '51220101', 'sibling': '', 'name': '悲しみを断つための強さ'},
        {'slot': '10003', 'area': '5143', 'dungeon': '514301', 'mission': '51430101', 'sibling': '', 'name': '孤高極めし皇帝'},
        {'slot': '10004', 'area': '4242', 'dungeon': '424201', 'mission': '42420101', 'sibling': '', 'name': '舞い降りる帝王'},
        {'slot': '10005', 'area': '6202', 'dungeon': '620201', 'mission': '62020101', 'sibling': '', 'name': '竜王と武神の影'},
        {'slot': '10006', 'area': '6203', 'dungeon': '620301', 'mission': '62030101', 'sibling': '', 'name': '共闘せし八賢者'},
        {'slot': '10007', 'area': '4262', 'dungeon': '426201', 'mission': '42620101', 'sibling': '', 'name': '想いが結びつけた魂'},
        {'slot': '10008', 'area': '4263', 'dungeon': '426301', 'mission': '42630101', 'sibling': '', 'name': '王国最強の座を巡って'},
        {'slot': '10009', 'area': '5154', 'dungeon': '515401', 'mission': '51540101', 'sibling': '', 'name': 'ウェポンの鍵'},
        {'slot': '10010', 'area': '4313', 'dungeon': '431301', 'mission': '43130101', 'sibling': '', 'name': '青きクリスタルを継ぐ者'},
        {'slot': '10011', 'area': '4322', 'dungeon': '432201', 'mission': '43220101', 'sibling': '', 'name': '好敵手のエリート部隊'},
        {'slot': '10012', 'area': '4323', 'dungeon': '432301', 'mission': '43230101', 'sibling': '', 'name': 'ヒーローを蝕むオメガの種子'},
        {'slot': '10013', 'area': '4353', 'dungeon': '435301', 'mission': '43530101', 'sibling': '', 'name': '修羅たちを鎮める者'},
        {'slot': '10014', 'area': '4355', 'dungeon': '435501', 'mission': '43550101', 'sibling': '', 'name': '完全なる均衡を拒む者たち'},
        {'slot': '10015', 'area': '5164', 'dungeon': '516401', 'mission': '51640101', 'sibling': '', 'name': 'ヴィセクトラム頂上決戦'},
        {'slot': '10016', 'area': '4364', 'dungeon': '436401', 'mission': '43640101', 'sibling': '', 'name': 'エネルギー変換施設・十闘星のナズー'},
        {'slot': '10017', 'area': '4411', 'dungeon': '441101', 'mission': '44110101', 'sibling': '', 'name': '戦なき世のシノビたち'},
        {'slot': '10018', 'area': '6372', 'dungeon': '637201', 'mission': '63720101', 'sibling': '', 'name': '常闇の後継者'},
        {'slot': '10019', 'area': '6374', 'dungeon': '637401', 'mission': '63740101', 'sibling': '', 'name': 'よみがえる三皇星'},
        {'slot': '10020', 'area': '6375', 'dungeon': '637501', 'mission': '63750101', 'sibling': '', 'name': '自由を懸けた決戦'},
        {'slot': '10021', 'area': '4542', 'dungeon': '454201', 'mission': '45420101', 'sibling': '', 'name': '解放されし真の力'},
        {'slot': '10022', 'area': '4623', 'dungeon': '462301', 'mission': '46230101', 'sibling': '', 'name': '大洋を巡る魔海竜'},
        {'slot': '10023', 'area': '4583', 'dungeon': '458301', 'mission': '45830101', 'sibling': '', 'name': '純粋なる破滅の力'},
        {'slot': '10101', 'area': '6282', 'dungeon': '628201', 'mission': '62820101', 'sibling': '', 'name': 'すべてを焼きつくす力'},
        {'slot': '10201', 'area': '4332', 'dungeon': '433201', 'mission': '43320101', 'sibling': '', 'name': '征服する暴君'},
        {'slot': '10202', 'area': '4333', 'dungeon': '433301', 'mission': '43330101', 'sibling': '', 'name': '飛竜と心を通わせた竜騎士'},
        {'slot': '10203', 'area': '6283', 'dungeon': '628301', 'mission': '62830101', 'sibling': '', 'name': '打倒帝国の意志'},
        {'slot': '10301', 'area': '4314', 'dungeon': '431401', 'mission': '43140101', 'sibling': '', 'name': '信じる心を持つ騎士'},
        {'slot': '10302', 'area': '6284', 'dungeon': '628401', 'mission': '62840101', 'sibling': '', 'name': '闇の氾濫に立ち向かう希望'},
        {'slot': '10303', 'area': '4552', 'dungeon': '455201', 'mission': '45520101', 'sibling': '', 'name': 'ノアの弟子たち'},
        {'slot': '10401', 'area': '4362', 'dungeon': '436201', 'mission': '43620101', 'sibling': '', 'name': '幻獣界を統べる者'},
        {'slot': '10402', 'area': '6313', 'dungeon': '631301', 'mission': '63130101', 'sibling': '', 'name': '空を制する竜騎士'},
        {'slot': '10501', 'area': '4232', 'dungeon': '423201', 'mission': '42320101', 'sibling': '', 'name': 'シルドラとの絆'},
        {'slot': '10502', 'area': '6192', 'dungeon': '619201', 'mission': '61920101', 'sibling': '', 'name': '王女を襲う凶矢'},
        {'slot': '10503', 'area': '6312', 'dungeon': '631201', 'mission': '63120101', 'sibling': '', 'name': '祖父ゆずりの希望の心'},
        {'slot': '10601', 'area': '4203', 'dungeon': '420301', 'mission': '42030101', 'sibling': '', 'name': '幻獣と人間を繋ぐ力'},
        {'slot': '10602', 'area': '4352', 'dungeon': '435201', 'mission': '43520101', 'sibling': '', 'name': '壊乱の道化師'},
        {'slot': '10603', 'area': '6302', 'dungeon': '630201', 'mission': '63020101', 'sibling': '', 'name': '厳しい鍛錬の成果'},
        {'slot': '10604', 'area': '4382', 'dungeon': '438201', 'mission': '43820101', 'sibling': '', 'name': 'オペラ劇場・壇上'},
        {'slot': '10605', 'area': '6343', 'dungeon': '634301', 'mission': '63430101', 'sibling': '', 'name': 'エンジンに絡みつく触手'},
        {'slot': '10701', 'area': '4224', 'dungeon': '422401', 'mission': '42240101', 'sibling': '', 'name': 'タークスの本気'},
        {'slot': '10702', 'area': '4282', 'dungeon': '428201', 'mission': '42820101', 'sibling': '', 'name': '神羅の後継者'},
        {'slot': '10703', 'area': '6182', 'dungeon': '618201', 'mission': '61820101', 'sibling': '', 'name': '伝説の英雄の力'},
        {'slot': '10704', 'area': '6224', 'dungeon': '622401', 'mission': '62240101', 'sibling': '', 'name': '守るための拳'},
        {'slot': '10705', 'area': '4343', 'dungeon': '434301', 'mission': '43430101', 'sibling': '', 'name': 'VSサンプル:H0512'},
        {'slot': '10706', 'area': '4633', 'dungeon': '463301', 'mission': '46330101', 'sibling': '', 'name': 'VS ジェネシス'},
        {'slot': '10707', 'area': '4641', 'dungeon': '464101', 'mission': '46410101', 'sibling': '', 'name': '狙われたS細胞'},
        {'slot': '10708', 'area': '4672', 'dungeon': '467201', 'mission': '46720101', 'sibling': '', 'name': 'タークス乱入'},
        {'slot': '10801', 'area': '4293', 'dungeon': '429301', 'mission': '42930101', 'sibling': '', 'name': 'ペンは剣よりも強し'},
        {'slot': '10802', 'area': '6234', 'dungeon': '623401', 'mission': '62340101', 'sibling': '', 'name': '愛犬と通わす心'},
        {'slot': '10901', 'area': '6262', 'dungeon': '626201', 'mission': '62620101', 'sibling': '', 'name': 'アレクサンドリアを背負う覚悟'},
        {'slot': '10902', 'area': '4713', 'dungeon': '471301', 'mission': '47130101', 'sibling': '', 'name': 'VS ガーランド'},
        {'slot': '11001', 'area': '5163', 'dungeon': '516301', 'mission': '51630101', 'sibling': '', 'name': '蘇りしエボンの聖獣'},
        {'slot': '11002', 'area': '4363', 'dungeon': '436301', 'mission': '43630101', 'sibling': '', 'name': 'イサールの召喚獣'},
        {'slot': '11003', 'area': '6402', 'dungeon': '640201', 'mission': '64020101', 'sibling': '', 'name': 'ロンゾの誇り'},
        {'slot': '11004', 'area': '4663', 'dungeon': '466301', 'mission': '46630101', 'sibling': '', 'name': 'それぞれの物語'},
        {'slot': '11101', 'area': '4272', 'dungeon': '427201', 'mission': '42720101', 'sibling': '', 'name': '未来を灯すからくり士'},
        {'slot': '11201', 'area': '6303', 'dungeon': '630301', 'mission': '63030101', 'sibling': '', 'name': '悪逆非道の賞金稼ぎ'},
        {'slot': '11202', 'area': '6422', 'dungeon': '642201', 'mission': '64220101', 'sibling': '', 'name': '復讐のジャッジマスター'},
        {'slot': '11301', 'area': '6274', 'dungeon': '627401', 'mission': '62740101', 'sibling': '', 'name': '新たな世界へ導く解放者'},
        {'slot': '11501', 'area': '4393', 'dungeon': '439301', 'mission': '43930101', 'sibling': '', 'name': '水神の誓約'},
        {'slot': '11601', 'area': '4693', 'dungeon': '469301', 'mission': '46930101', 'sibling': '', 'name': '炎影の真実'},
        {'slot': '11701', 'area': '4632', 'dungeon': '463201', 'mission': '46320101', 'sibling': '', 'name': 'ティアマット討伐'},
        {'slot': '11801', 'area': '6243', 'dungeon': '624301', 'mission': '62430101', 'sibling': '', 'name': '０組を導く力'},
        {'slot': '11802', 'area': '4622', 'dungeon': '462201', 'mission': '46220101', 'sibling': '', 'name': 'ジュデッカ会戦'},
        {'slot': '33', 'area': '6285', 'dungeon': '628501', 'mission': '62850101', 'sibling': '', 'name': 'クリスタルタワー・探索'},
        {'slot': '22', 'area': '4181', 'dungeon': '418101', 'mission': '41810101', 'sibling': '', 'name': '幻獣界を統べる者'},
        {'slot': '21', 'area': '4041', 'dungeon': '404101', 'mission': '40410101', 'sibling': '', 'name': 'オペラ劇場・壇上'},
        {'slot': '25', 'area': '4161', 'dungeon': '416101', 'mission': '41610101', 'sibling': '', 'name': '蘇りしエボンの聖獣'},
        {'slot': '77', 'area': '6152', 'dungeon': '615201', 'mission': '61520101', 'sibling': '', 'name': 'イサールの召喚獣'},
        {'slot': '10', 'area': '4151', 'dungeon': '415101', 'mission': '41510101', 'sibling': '', 'name': '悪逆非道の賞金稼ぎ'},
        {'slot': '80', 'area': '4342', 'dungeon': '434201', 'mission': '43420101', 'sibling': '', 'name': '魔晶具の闇'},
        {'slot': '84', 'area': '4722', 'dungeon': '472201', 'mission': '47220101', 'sibling': '', 'name': '灰の赫槍'},
        {'slot': '24', 'area': '6293', 'dungeon': '629301', 'mission': '62930101', 'sibling': '', 'name': '兵士の昇格'},
        {'slot': '25', 'area': '4372', 'dungeon': '437201', 'mission': '43720101', 'sibling': '', 'name': 'ハドラーVSバラン'},
        {'slot': '26', 'area': '4373', 'dungeon': '437301', 'mission': '43730101', 'sibling': '', 'name': '脅威の騎士・シグマ！！'},
        {'slot': '90', 'area': '6215', 'dungeon': '621501', 'mission': '62150101', 'sibling': '', 'name': '立ち塞がる獣王'},
        {'slot': '220', 'area': '4302', 'dungeon': '430201', 'mission': '43020101', 'sibling': '', 'name': '煌めきを増すラピスラズリ'},
        {'slot': '230', 'area': '4303', 'dungeon': '430301', 'mission': '43030101', 'sibling': '', 'name': '煌めきを増す真珠'},
        {'slot': '210', 'area': '4304', 'dungeon': '430401', 'mission': '43040101', 'sibling': '', 'name': '義賊の誇り'},
        {'slot': '80', 'area': '4653', 'dungeon': '465301', 'mission': '46530101', 'sibling': '', 'name': 'リュオン街道の戦い'},
        {'slot': '210', 'area': '4212', 'dungeon': '421201', 'mission': '42120101', 'sibling': '', 'name': '選ばれし接触者の力'},
        {'slot': '240', 'area': '4213', 'dungeon': '421301', 'mission': '42130101', 'sibling': '', 'name': '眠れる憎悪の力'},
        {'slot': '230', 'area': '6391', 'dungeon': '639101', 'mission': '63910101', 'sibling': '', 'name': '力を求めた先にあるもの'},
        {'slot': '220', 'area': '4451', 'dungeon': '445101', 'mission': '44510101', 'sibling': '', 'name': '破壊者の脅威'},
        {'slot': '70', 'area': '4702', 'dungeon': '470201', 'mission': '47020101', 'sibling': '', 'name': '神と神を滅ぼす者'},
        {'slot': '24', 'area': '4402', 'dungeon': '440201', 'mission': '44020101', 'sibling': '', 'name': '燃やし尽くす焔'},
        {'slot': '27', 'area': '4403', 'dungeon': '440301', 'mission': '44030101', 'sibling': '', 'name': '大総統の憤怒'},
        {'slot': '26', 'area': '6362', 'dungeon': '636201', 'mission': '63620101', 'sibling': '', 'name': '兄弟が見た真理の扉'},
    )},
}

SEAL_SERVED = frozenset(entry['area'] for _tab, spec in SEAL_TABS.items() if spec['enabled']
                        for entry in spec['areas'])
SEAL_STORY_ORIGINALS = frozenset(('845', '725', '3040', '833', '855', '872', '785', '3063', '729', '746', '760', '849', '733'))
SEAL_AREAS = SEAL_SERVED | SEAL_STORY_ORIGINALS

JP_SEAL_TEST_KEYS = True
JP_SEAL_TEST_KEY_COUNT = 99
JP_SEAL_TEST_KEY_IDS = ('500000001', '500000002', '500000003', '500000004', '500000005')
FLAG_NAME = 'jp_seal_room.json'

SEAL_START_IDS = ('BSq28mwY', '29JRaDbd')
SEAL_END_IDS = ('x5Unqg2d', 'v51PM7wj', 'V3CiWT0r')
MISSION_GROUP, MISSION_KEY = 'jQsE54Iz', 'qo3PECw6'

_state = {'server': None, 'flag_path': None, 'rows': None, 'keys_done': False, 'carriers': EVENT_GATE_CARRIERS,
          'items': {}, 'charged': None}


def _log(msg):
    print('JP seal room: ' + msg, flush=True)


def _flag_path(server):
    try:
        state_file = server.st.STATE_FILE
    except AttributeError:
        return None
    return os.path.join(os.path.dirname(os.path.abspath(state_file)), FLAG_NAME)


def _done_grant():
    if _state.get('keys_done'):
        return True
    path = _state['flag_path']
    if not path:
        return False
    try:
        with open(path, encoding='utf-8') as fh:
            done = bool(json.load(fh).get('test_keys'))
    except (OSError, ValueError):
        return False
    if done:
        _state['keys_done'] = True
    return done


def _mark_grant(detail):
    _state['keys_done'] = True
    path = _state['flag_path']
    if not path:
        return
    try:
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump({'test_keys': True, 'detail': detail}, fh)
    except OSError as exc:
        _log('test-key flag not written: ' + str(exc))


def ensure_test_keys(server):
    if not JP_SEAL_TEST_KEYS or _done_grant():
        return []
    import ffbe_player as fp
    import player_state as ps
    player = fp.State.player
    if player is None or getattr(player, 'mode', '') == 'frozen':
        return []
    granted = []
    for item_id in JP_SEAL_TEST_KEY_IDS:
        have = player.item_count(ps.BAG_ITEM_TYPE, item_id)
        if have < JP_SEAL_TEST_KEY_COUNT:
            player.grant_item(ps.BAG_ITEM_TYPE, item_id, JP_SEAL_TEST_KEY_COUNT - have)
            granted.append((item_id, JP_SEAL_TEST_KEY_COUNT))
    if granted:
        try:
            player.save(server.st.STATE_FILE)
        except Exception as exc:  # noqa: BLE001 - the keys must never break the reply
            _log('keys granted but save failed: %r' % (exc,))
    _mark_grant(','.join('%s:%d' % pair for pair in granted) or 'already >= %d' % JP_SEAL_TEST_KEY_COUNT)
    _log('test keys %s' % (granted or 'already at %d' % JP_SEAL_TEST_KEY_COUNT,))
    return granted


def _open_missions_by_dungeon(missions):
    by_dungeon = {}
    for mid, row in missions.items():
        if not isinstance(row, dict) or str(row.get('1C7GDEv4') or '') != '':
            continue
        did = str(row.get('U9iHsau3') or '')
        if did and str(mid):
            by_dungeon.setdefault(did, []).append(str(mid))
    for mids in by_dungeon.values():
        mids.sort(key=int)
    return by_dungeon


def _build_item_map():
    by_dungeon = {}
    try:
        by_dungeon = _open_missions_by_dungeon(_master_rows('F_MISSION_MST.ndjson', 'qo3PECw6'))
    except OSError:
        pass
    items = {}
    for tab in sorted(SEAL_TABS):
        spec = SEAL_TABS[tab]
        if not spec['enabled']:
            continue
        item_id = str(spec['item'])
        for entry in spec['areas']:
            for name in ('mission', 'sibling'):
                mission_id = str(entry.get(name) or '')
                if mission_id:
                    items[mission_id] = item_id
            if tab != 0:
                for mission_id in by_dungeon.get(entry['dungeon'], ()):
                    items[mission_id] = item_id
    return items


def _item_map():
    items = _state.get('items')
    if items is None:
        items = _build_item_map()
        _state['items'] = items
    return items


def seal_item_for(mission_id):
    return _item_map().get(str(mission_id or ''))


def _mission_of(req):
    if not isinstance(req, dict):
        return None
    rows = req.get(MISSION_GROUP)
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        mission_id = str(rows[0].get(MISSION_KEY) or '')
        if mission_id:
            return mission_id
    items = _item_map()
    for group in req.values():
        if not isinstance(group, list):
            continue
        for row in group:
            if isinstance(row, dict):
                mission_id = str(row.get(MISSION_KEY) or '')
                if mission_id in items:
                    return mission_id
    return None


def spend_entry(mission_id):
    item_id = seal_item_for(mission_id)
    if not item_id:
        return None
    if _state.get('charged') == str(mission_id):
        _log('entry %s already charged for this attempt; no second key' % mission_id)
        return None
    import ffbe_player as fp
    import player_state as ps
    player = fp.State.player
    if player is None:
        return None
    held = player.item_count(ps.BAG_ITEM_TYPE, item_id)
    if held < 1:
        _log('entry %s needs key %s but the save holds 0; charged nothing' % (mission_id, item_id))
        return None
    if not player.spend_item(ps.BAG_ITEM_TYPE, item_id, 1):
        _log('entry %s: key %s held %d but could not be spent' % (mission_id, item_id, held))
        return None
    _state['charged'] = str(mission_id)
    _log('entry %s: spent key %s (%d -> %d)' % (mission_id, item_id, held, held - 1))
    return item_id, held, held - 1


def on_mission_end(_req):
    _state['charged'] = None


def _master_rows(fname, key):
    import player_state as ps
    return ps._load_ndjson(fname, key)


def build_rows():
    if _state['rows'] is not None:
        return _state['rows']
    try:
        areas = _master_rows('F_AREA_MST.ndjson', 'uv60hgDW')
        dungeons = _master_rows('F_DUNGEON_MST.ndjson', 'U9iHsau3')
        missions = _master_rows('F_MISSION_MST.ndjson', 'qo3PECw6')
    except OSError as exc:
        _log('masters unavailable, no seal rows: ' + str(exc))
        _state['rows'] = []
        return _state['rows']
    by_dungeon = _open_missions_by_dungeon(missions)
    rows = []
    for tab in sorted(SEAL_TABS):
        spec = SEAL_TABS[tab]
        if not spec['enabled']:
            continue
        for entry in spec['areas']:
            area, dungeon = entry['area'], entry['dungeon']
            mission, sibling = entry['mission'], entry['sibling']
            problem = _validate(areas, dungeons, missions, entry)
            if problem:
                _log('tab %d area %s skipped: %s' % (tab, area, problem))
                continue
            art = SEAL_ART.get(area, ART)
            period = ({'VjJQ51uG': PARADE_WINDOW[0], 'm8ivD4NX': PARADE_WINDOW[1]}
                      if area in PARADE_AREAS else {})
            if tab != 0:
                emit_mids = [mission] + [m for m in by_dungeon.get(dungeon, []) if m != mission]
            else:
                emit_mids = [mission]
            for i, mid in enumerate(emit_mids):
                extra = period if i == 0 else {}
                rows.append(dict(_BASE_ROW, uv60hgDW=area, U9iHsau3=dungeon, qo3PECw6=mid,
                                 mTHe6pI0=spec['rule'], **{'4yT7FUqj': art}, **extra))
            if sibling:
                rows.append(dict(_BASE_ROW, uv60hgDW=area, U9iHsau3=dungeon, qo3PECw6=sibling,
                                 mTHe6pI0=spec['rule'], **{'4yT7FUqj': art}))
    _state['rows'] = rows
    return rows


PARADE_AREAS = ('650', '954', '2000', '2001', '2002', '2003', '2004', '2005', '2006', '2007', '2008')
PARADE_WINDOW = ('2020-01-01 00:00:00', '2037-12-31 23:59:59')


def _parade_rows(dungeons, missions):
    by_dungeon = _open_missions_by_dungeon(missions)
    first = {}
    for mission_id, mission in missions.items():
        d = str(mission.get('U9iHsau3'))
        if d not in first or int(mission_id) < int(first[d]):
            first[d] = mission_id
    rows = []
    seen = set()
    parade_dungeons = []
    for dungeon_id, dungeon in sorted(dungeons.items()):
        area_id = str(dungeon.get('uv60hgDW') or '')
        if area_id not in PARADE_AREAS or str(dungeon.get('69fVGgcI')) != '1':
            continue
        mid = first.get(dungeon_id, '')
        rows.append(dict(_BASE_ROW, uv60hgDW=area_id, U9iHsau3=dungeon_id,
                         qo3PECw6=mid, mTHe6pI0='',
                         VjJQ51uG=PARADE_WINDOW[0], m8ivD4NX=PARADE_WINDOW[1]))
        parade_dungeons.append(dungeon_id)
        if mid:
            seen.add((area_id, mid))
    key_count = 0
    for dungeon_id, dungeon in sorted(dungeons.items()):
        area_id = str(dungeon.get('uv60hgDW') or '')
        if not dungeon.get('4TMf2Kjy') or area_id in SEAL_AREAS:
            continue
        for mid in by_dungeon.get(dungeon_id, ()):
            if (area_id, mid) in seen:
                continue
            rows.append(dict(_BASE_ROW, uv60hgDW=area_id, U9iHsau3=dungeon_id,
                             qo3PECw6=mid, mTHe6pI0='',
                             VjJQ51uG=PARADE_WINDOW[0], m8ivD4NX=PARADE_WINDOW[1]))
            seen.add((area_id, mid))
            key_count += 1
    _log('parade period rows: %s (+ %d key-item rows)' % (','.join(parade_dungeons) or '-', key_count))
    return rows


def parade_rows():
    if _state.get('parade_rows') is None:
        try:
            _state['parade_rows'] = _parade_rows(_master_rows('F_DUNGEON_MST.ndjson', 'U9iHsau3'),
                                                 _master_rows('F_MISSION_MST.ndjson', 'qo3PECw6'))
        except OSError as exc:
            _log('masters unavailable, no parade rows: ' + str(exc))
            _state['parade_rows'] = []
    return _state['parade_rows']


_BASE_ROW = {
    'qnUhs32P': GATE_TAB,
    'VjJQ51uG': PARADE_WINDOW[0], 'm8ivD4NX': PARADE_WINDOW[1], 'NTXoA6e2': WINDOW_START,
    '7Gvw6J82': WINDOW_END, 'V48um7Jw': WINDOW_END,
    '4yT7FUqj': ART,
    '0iWgxc1X': '0', '45wVefcS': '', '5mouF8P1': '', 'B2FW5Qjq': '',
    'C8Qf5bs6': '0', 'ET8L6iDw': '0', 'M1p3ehVU': '', 'MrxFQ63W': '',
    'QCLs6SV8': '0', 'oY0vAuE9': '0', 'vnhT2EM5': '', 'xm7c08IS': '0',
    'z0ft1PK8': '0',
}


def _validate(areas, dungeons, missions, entry):
    area = areas.get(entry['area'])
    if not area:
        return 'area not in F_AREA_MST'
    if str(area.get('9Pb24aSy')) != '2':
        return 'area world %r != 2 (getAreaMstList reads world 2)' % (area.get('9Pb24aSy'),)
    dungeon = dungeons.get(entry['dungeon'])
    if not dungeon:
        return 'dungeon not in F_DUNGEON_MST'
    if str(dungeon.get('uv60hgDW')) != entry['area']:
        return 'dungeon belongs to area %r' % (dungeon.get('uv60hgDW'),)
    for key, mission_id in (('mission', entry['mission']), ('sibling', entry.get('sibling') or '')):
        if not mission_id:
            continue
        mission = missions.get(mission_id)
        if not mission:
            return key + ' not in F_MISSION_MST'
        if str(mission.get('U9iHsau3')) != entry['dungeon']:
            return key + ' belongs to dungeon %r' % (mission.get('U9iHsau3'),)
        if str(mission.get('juA0Z4m7')) != '0' or str(mission.get('1C7GDEv4')) != '':
            return key + ' is not open on the schedule (juA0Z4m7 %r, 1C7GDEv4 %r)' % (
                mission.get('juA0Z4m7'), mission.get('1C7GDEv4'))
    return ''


def add_rows(out, rows):
    if not isinstance(out, dict) or not rows:
        return out
    owned = {str(row.get('uv60hgDW')) for row in rows} & SEAL_AREAS
    existing = [dict(r) for r in (out.get(EVENT_GATE_TAG) or []) if isinstance(r, dict)]
    kept = [r for r in existing if str(r.get('uv60hgDW')) not in owned]
    dropped = len(existing) - len(kept)
    seen = {(str(r.get('uv60hgDW')), str(r.get('qo3PECw6'))) for r in kept}
    added = []
    for row in rows:
        key = (str(row.get('uv60hgDW')), str(row.get('qo3PECw6')))
        if key in seen:
            continue
        added.append(dict(row))
        seen.add(key)
    out = dict(out)
    out[EVENT_GATE_TAG] = kept + added
    if dropped:
        _log('dropped %d non-seal row(s) of seal areas' % dropped)
    return out


def _reply_id(args, kwargs):
    reply_id = kwargs.get('reply_id')
    if reply_id is None and args:
        reply_id = args[0]
    return reply_id


def install(server):
    import capture_server as cs
    if getattr(cs, '_jp_seal_room_installed', False):
        return
    _state['server'] = server
    _state['flag_path'] = _flag_path(server)
    import ffbe_player as fp
    carriers = tuple(str(c) for c in (getattr(fp, 'EVENT_GATE_CARRIERS', None) or EVENT_GATE_CARRIERS))
    _state['carriers'] = carriers
    inner = cs.reply_pipeline

    def reply_pipeline(spec, *args, **kwargs):
        out = inner(spec, *args, **kwargs)
        reply_id = _reply_id(args, kwargs)
        try:
            ensure_test_keys(server)
        except Exception as exc:  # noqa: BLE001 - test keys must never break a reply
            _log('test-key grant failed: %r' % (exc,))
        if reply_id not in _state['carriers']:
            return out
        try:
            return add_rows(add_rows(out, build_rows()), parade_rows())
        except Exception as exc:  # noqa: BLE001 - the seal rows must never break a reply
            _log('row append failed: %r' % (exc,))
            return out

    cs.reply_pipeline = reply_pipeline
    cs._jp_seal_room_installed = True
    _state['items'] = None
    import exvius_actions as actions
    handlers = actions._all_handlers()

    def wrap(rid, hook):
        original = handlers.get(rid)

        def handler(spec, req):
            if original is None:
                return spec
            spent = None
            try:
                spent = hook(req)
            except Exception as exc:  # noqa: BLE001 - the entry cost must never break the request
                _log(rid + ' hook failed: %r' % (exc,))
            try:
                return original(spec, req)
            except Exception:
                if isinstance(spent, tuple) and len(spent) >= 1:
                    try:
                        import ffbe_player as fp
                        import player_state as ps
                        p = fp.State.player
                        if p is not None:
                            p.grant_item(ps.BAG_ITEM_TYPE, spent[0], 1)
                            _state['charged'] = None
                    except Exception:  # noqa: BLE001
                        pass
                raise

        handlers[rid] = handler

    for rid in SEAL_START_IDS:
        wrap(rid, lambda req: spend_entry(_mission_of(req)))
    for rid in SEAL_END_IDS:
        wrap(rid, on_mission_end)
    enabled = ','.join('%d(%s,%s)' % (t, SEAL_TABS[t]['rule'], SEAL_TABS[t]['item'])
                       for t in sorted(SEAL_TABS) if SEAL_TABS[t]['enabled'])
    _log('installed: tabs %s, carriers %s, test keys %s (lazy init)'
         % (enabled or 'none', ','.join(carriers), JP_SEAL_TEST_KEYS))
