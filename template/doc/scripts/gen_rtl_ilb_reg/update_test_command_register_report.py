#!/usr/bin/env python3
"""Document the implemented factory commands/RD_TEST bytes, without editing RTL.

The state-byte expressions are read from dig_core. Register definitions here
describe the RTL extension, not a regenerated or silently modified workbook.
"""
from pathlib import Path
import importlib.util
import json
import re

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / 'doc/outputs/JWQ79825_design_report/JWQ79825_design_report.md'
ASSETS = REPORT.parent / 'svgs/rd_test'
SPECS = REPORT.parent / 'specs/rd_test_registers.json'
spec = importlib.util.spec_from_file_location('bitfield', ROOT/'doc/scripts/make_bitfield_svg.py')
bitfield = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bitfield)


def field(label, msb, lsb, desc, access='R'):
    return dict(label=label, msb=msb, lsb=lsb, type=access, description=desc)


def reserved(msb, lsb):
    return field('Res', msb, lsb, '固定返回0；写入该地址不构成寄存器写操作。', 'none')


def anchor(addr):
    return f'sec-rd-test-{addr:02x}'


COMMANDS = [
    dict(name='WR_TEST_UNLOCK', code=0x14, addr=0x20,
         payload='D=0x25；其他值不解锁，不清除已经取得的授权',
         condition='合法command frame、实际scan未激活、factory输入经两级FCL同步为1；此命令不要求已经解锁',
         effect='置authorized_o=1；只在进入时检查factory。factory随后下降不撤销授权；不直接进入functional或eFuse模式。',
         lifecycle='POR/合格外部RST清授权；WR_RST保留；模式切换不清授权。',
         example='C=0x14,D=0x25，然后按用途发送WR_TEST_MODE。'),
    dict(name='WR_TEST_MODE', code=0x16, addr=0x21,
         payload='D=0x26 scan；0x27 fast；0x28 eFuse；0x29 functional；其他值保持原状态',
         condition='合法command frame、已解锁、实际scan未激活',
         effect='保存最后有效mode码。26将scan请求置1；27将fast请求置1且不自动置scan。scan/fast请求独立保持；28/29分别选择eFuse/functional，其他有效模式撤销这两种授权。离开eFuse模式清control。',
         lifecycle='POR/RST清mode和请求；WR_RST保留。mode镜像不是scan/fast实际输出位图，后写模式不会自动清早先的scan/fast请求。',
         example='解锁后C=0x16,D=0x29；检查RD_TEST0x21=0x29，再写0x17/18/19。'),
    dict(name='WR_TEST_DIG_MUX', code=0x17, addr=0x22,
         payload='D[6:0]为选择码，D[7]忽略、镜像为0；0为正常DELAYOUT',
         condition='合法command frame、已解锁、functional模式、实际scan未激活',
         effect='1～101及103～106选择105个实时单bit观测源；102及107～127恢复正常DELAYOUT。有效源高请求PAD拉低；测试复用不增加同步/滤波。',
         lifecycle='POR/RST清选择；factory下降、WR_RST、模式退出保留选择。退出functional立即关闭复用，再进入使用保留选择。',
         example='C=0x17,D=0x17选择efuse_load_done（十进制23）；RD_TEST0x22返回0x17。'),
    dict(name='WR_TEST_ANALOG_MUX', code=0x18, addr=0x23,
         payload='D[5:0]保存；D[7:6]丢弃；1～32有效，0或33～63无one-hot输出',
         condition='合法command frame、已解锁、functional模式、实际scan未激活',
         effect='functional有效时code=n产生analog_mux_o[n-1]=1，送d2a_analog_test_mux_code[31:0]；模拟负责SVBATT复用。非法码仍可在低6bit镜像读回，但译码输出为0。',
         lifecycle='POR/RST清镜像；WR_RST和模式退出保留镜像，退出functional门控输出为0。',
         example='C=0x18,D=0x20选择第32路；RD_TEST0x23返回0x20。'),
    dict(name='WR_TEST_OTHERS', code=0x19, addr=0x24,
         payload='保存D & 0x5F：bit6=IDDQ请求，bit[4:0]=clamp选择；bit7/5固定0',
         condition='合法command frame、已解锁、functional模式、实际scan未激活',
         effect='clamp code 1～18关闭对应一路active clamp，0或19～31输出0。bit6使能IDDQ请求，经内部同步和16次clk_int采样后自动提出scan请求；模拟承担真实LS/使能/关钟交接。bit5 dis_deglitch尚未实施，写1也读0。',
         lifecycle='POR/RST清镜像；WR_RST/退出functional保留配置，退出后clamp/IDDQ功能门控为0；独立scan请求可能继续保持。',
         example='C=0x19,D=0x01选择OUT1 clamp；C=0x19,D=0x20写入后bit5仍为0。'),
    dict(name='WR_EFUSE_BANK', code=0x1A, addr=0x25,
         payload='D[7:0]为bank镜像；具体有效bank范围由模拟eFuse宏定义',
         condition='合法command frame、已解锁、eFuse模式、实际scan未激活，且control_o[3]=0',
         effect='保存bank_o；eFuse模式下由efuse_program_if送d2a_reg_bank。fire请求为1时阻止bank修改，即使实际fire因非法data而被抑制。',
         lifecycle='POR/RST清零；WR_RST/退出模式保留镜像，退出eFuse模式的物理输出门控为0。',
         example='解锁、C=0x16,D=0x28；确保control bit3=0，再C=0x1A,D=bank。'),
    dict(name='WR_EFUSE_DATA', code=0x1B, addr=0x26,
         payload='任意D[7:0]可存储；真正fire要求非零one-hot',
         condition='合法command frame、已解锁、eFuse模式、实际scan未激活，且control_o[3]=0',
         effect='保存data_o。data=0或多bit为1不拒绝该写入，但efuse_program_if会抑制实际fire。读回镜像不等于宏已烧写成功。',
         lifecycle='POR/RST清零；WR_RST/退出模式保留镜像，物理输出在eFuse模式外为0。',
         example='C=0x1B,D=0x04为合法单bit烧写数据；D=0x03仍可读回，但实际fire被抑制。'),
    dict(name='WR_EFUSE_CONTROL', code=0x1C, addr=0x27,
         payload='保存D[4:0]={power,fire,program,read,test}，D[7:5]固定0',
         condition='合法command frame、已解锁、eFuse模式、实际scan未激活；控制写入本身不受旧fire bit阻止',
         effect='输出请求为保持电平，没有自动烧写脉冲、busy/done或宽度保证。实际fire=mode && control[3] && data非零one-hot；其余控制位由mode门控。先清fire才能改bank/data。',
         lifecycle='POR/RST或有效模式命令离开eFuse模式清control；WR_RST保留。0x27读回保存的请求，不是实际fire反馈。',
         example='C=0x1C,D=0x00先清fire；设置bank/data后按宏合同设置power/program/fire；结束显式撤fire。'),
    dict(name='RD_TEST', code=0x1D, addr=None,
         payload='D[7:0]为直接byte地址；00有效，不能按CD选择mask解释',
         condition='合法command frame、已解锁、read scheduler空闲且无SDO abort；当前译码不额外要求functional模式',
         effect='每次命令返回一个冻结byte；未定义地址在授权后返回0，未授权不启动响应。0x7D/7E/7F控制状态快照，0x5B成功完整发送后请求清CRC历史；其他状态读不清诊断。',
         lifecycle='WR_RST不释放快照、不清测试镜像/CRC历史；响应abort不提交CRC读清；POR/RST按各来源复位合同处理。',
         example='C=0x1D,D=0x7D发起；D=0x7E轮询至bit[1:0]=01；再按地址读状态；最后D=0x7F释放。'),
]


def registers():
    rows = []
    def add(addr, name, desc, fields, source, reset, access='R', write=None, notes=''):
        r=dict(address=f'{addr:02X}H', addr=addr, register=name, width=8,
               description=desc, fields=fields, source=source, reset=reset,
               access=access, write=write, notes=notes)
        assert bitfield.validate_and_width(r)==8
        rows.append(r)
    for a in range(24):
        fields=[field('efuse_byte',7,0,f'原始a2d_efuse_data[{8*a+7}:{8*a}]，不反转byte内位序。')]
        note='eFuse必须加载完成且跨FCL采样期间稳定；读操作不触发烧写或清除。'
        if 0x0B<=a<=0x12:
            note+=f' 同时为ECID{a-0x0A}，对应ECID[{8*(a-0x0B)+7}:{8*(a-0x0B)}]；末两byte也保留OTP原值。'
        if a==0x13:
            fields=[field('otp_other',7,5,'原始eFuse[159:157]，本数字选择逻辑不解释，不强制0。'),
                    field('fast_scb_en',4,4,'eFuse[156]，允许独立fast-SCB电流AND电压路径；仍受逐路shutdown配置控制。'),
                    field('trim_rsv',3,3,'eFuse[155]，SCB trim保留位；原始读回仍保留OTP值。'),
                    field('scb_or',2,2,'eFuse[154]：引入CV时0=AND、1=OR；只作用于EXT允许范围。'),
                    field('scb_cv',1,1,'eFuse[153]：0=电流Basic，1=在EXT允许范围引入电压条件。'),
                    field('scb_short',0,0,'eFuse[152]：0=510拍长滤波，1=level_deb连续三次短确认；不改变独立fast路径。')]
        if a==0x17:note+=' 存储CRC8；覆盖原始[183:0]，poly4D/init00，MSB183先行；读此byte不清CRC历史。'
        add(a,f'efuse_raw_{a:02x}',f'原始eFuse global byte 0x{a:02X}',fields,
            f'efuse_fcl[{8*a+7}:{8*a}]（两级FCL采样）','00H（FCL采样链复位）；加载后取OTP',notes=note)
    common='POR/合格外部RST清镜像；WR_RST、factory下降保持。RD_TEST本身只读；通过关联command写入。'
    mirrors=[
      (0x20,'test_unlock','授权密码镜像',[field('unlock_image',7,0,'authorized=1返回25H，否则00H；实际存储是授权flag，不是8bit密码寄存器。')],'authorized_o ? 8\'h25 : 8\'h00',0x14,common),
      (0x21,'test_mode','最后有效模式码',[field('mode_code',7,0,'26H=scan、27H=fast、28H=eFuse、29H=functional；00H为复位值。')],'mode_o',0x16,common+' scan/fast为独立保持请求，此byte不报告其完整实际组合。'),
      (0x22,'digital_mux','数字debug选择',[reserved(7,7),field('debug_select',6,0,'0正常；1～101、103～106有效；102、107～127正常DELAYOUT。')],"{1'b0,digital_mux_o}",0x17,common+' 离开functional保留选择但关闭debug效果。'),
      (0x23,'analog_mux','模拟mux选择',[reserved(7,6),field('analog_select',5,0,'1～32译码为输出[n-1]；0和33～63物理输出为0，低6bit仍可读回。')],'analog_mux_o',0x18,common+' 退出functional保持镜像但输出为0。'),
      (0x24,'test_others','IDDQ/clamp及待实施项',[reserved(7,7),field('en_iddq',6,6,'functional门控的IDDQ请求；内部同步并计16次后提出scan，真实模拟动作须宏合同。'),reserved(5,5),field('clamp_select',4,0,'1～18译码OUT1～18 clamp-disable；0或19～31输出0。')],'others_o',0x19,common+' bit5 dis_deglitch尚未实施，固定0；模式退出门控作用。'),
      (0x25,'efuse_bank','eFuse bank请求镜像',[field('bank',7,0,'保存的bank编号；实际可用编号由eFuse宏定义。')],'bank_o',0x1A,common+' eFuse模式且旧control[3]=0时可改；退出模式镜像保留、物理输出0。'),
      (0x26,'efuse_data','eFuse data请求镜像',[field('program_data',7,0,'任意值可保存；实际fire只允许非零one-hot，0或多bit会抑制fire。')],'data_o',0x1B,common+' 旧control[3]=1时禁止修改；先通过0x1C清fire。'),
      (0x27,'efuse_control','eFuse控制请求镜像',[reserved(7,5),field('power',4,4,'trim_power请求。'),field('fire_req',3,3,'保存的fire请求；实际fire还受eFuse mode及非零one-hot data门控。'),field('program',2,2,'trim_program请求。'),field('read',1,1,'trim_read请求。'),field('test',0,0,'trim_test请求。')],'control_o',0x1C,common+' 有效模式命令离开eFuse时清control；这是请求镜像，不是实际fire/busy/done反馈。')]
    for a,n,d,f,src,cmd,notes in mirrors:
        add(a,n,d,f,src,'00H','R（关联command写）',cmd,notes)
    core=(ROOT/'rtl/top/dig_core.sv').read_text()
    images={int(off)//8+0x30:expr.strip() for off,expr in re.findall(
        r'assign\s+test_image\s*\[(\d+)\s*\+:\s*8\]\s*=\s*([^;]+);',core)}
    assert set(images)==set(range(0x30,0x5D))
    descriptions={'i_out_on_status':'原始输出反馈，0=ON、1=OFF',
        'control_on':'数字控制ON意图，1=请求打开','run_enable':'通道运行许可，1=允许',
        'out_on_req':'安全门控后的最终ON请求，1=ON',
        'out_scb_sync':'已同步SCB输入，1=故障有效','out_scg_sync':'已同步SCG输入，1=故障有效',
        'out_ol_sync':'已同步OL输入，1=诊断有效','out_otw_sync':'已同步OTW输入，1=警告有效',
        'out_otsd_sync':'已同步OTSD输入，1=关断有效',
        'otw_confirm':'OTW滤波确认电平，非历史锁存，1=已确认'}
    for a,expr in images.items():
        n=f'status_{a:02x}'; notes=''
        state=re.fullmatch(r'output_state_debug\[(\d+) \+: 8\]',expr)
        if state or a==0x36:
            low=int(state[1]) if state else 32; width=8 if state else 4
            f=([reserved(7,4)] if width==4 else [])
            for b in reversed(range(0,width,2)):
                ch=(low+b)//2+1;f.append(field(f'out{ch}_state',b+1,b,f'OUT{ch}状态：0=A/OFF，1=B/ON，2=C/SHORT_OFF，3=D/OTSD_OFF。'))
            desc=f'输出FSM状态[{low+width-1}:{low}]'
        elif a==0x40:
            f=[reserved(7,2),field('wdt_state',1,0,'0=MONITOR，1=WAIT_DATA，2=WAIT_READ，3=WAIT_OUTPUT。')];desc='watchdog恢复状态'
        elif a in (0x41,0x42,0x47,0x5A):
            signal={0x41:'wdt_output_permit',0x42:'wdt_ok',0x47:'out1516_delres_active_debug',0x5A:'tx_busy_debug'}[a]
            text={0x41:'1=watchdog允许输出；0=阻断。',0x42:'wdt_output_permit的别名，回读相同。',0x47:'1=OUT15/16共用延迟复位计时有效。',0x5A:'1=MSC读响应忙，包含等待/启动/发送；FCL域来源，快照捕获受读事务本身影响。'}[a]
            f=[reserved(7,1),field(signal,0,0,text)];desc=signal
        elif a in (0x43,0x44):
            f=[field('outreg_payload',7,0,'功能域实际消费的OUTREG原始payload byte；0=ON、1=OFF；保留MSC原始位序。')];desc='OUTREG功能域镜像'+('低byte' if a==0x43 else '高byte')
        elif a in (0x45,0x46):
            typ='control' if a==0x45 else 'permit'
            f=[reserved(7,2),field(f'out16_{typ}',1,1,'OUT16：1=ON意图/运行允许。'),field(f'out15_{typ}',0,0,'OUT15：1=ON意图/运行允许。')];desc='OUT15/16'+('控制意图' if a==0x45 else '运行许可')
        elif a==0x5B:
            f=[reserved(7,2),field('crc_history',1,1,'CRC错误历史，POR清，外部RST/WR_RST保留；成功完整0x5B响应后读清，错误置位优先。','RC'),field('crc_live',0,0,'load_done高时的实时CRC不匹配，只读；0x5B响应不解除持续错误。')]
            desc='CRC独立实时/历史状态';notes='不读取snapshot中0x5B槽位；使用crc_fcl_q独立两级FCL采样，不要求snapshot valid。历史源仅POR清，但FCL采样级在RST后暂时返回0直到重新采样。'
            add(a,n,desc,f,'msc_test_readback.crc_i={crc_fcl_q[1],crc_fcl_q[0]}','源history=0；live依赖数据','R / bit1成功响应RC',notes=notes);continue
        else:
            source=next(k for k in descriptions if re.search(r'\b'+k+r'\b',expr))
            desc=descriptions[source]
            if f'{source}[17:16]' in expr:
                f=[field('out18_17',7,6,f'bit7=OUT18、bit6=OUT17；{desc}。'),field('out14_9',5,0,f'bit5..0=OUT14..9；{desc}。')]
            elif f'{source}[15:14]' in expr:
                f=[reserved(7,2),field('out16_15',1,0,f'bit1=OUT16、bit0=OUT15；{desc}。')]
            else:
                assert f'{source}[7:0]' in expr,(a,expr)
                f=[field('out8_1',7,0,f'bit7..0=OUT8..1；{desc}。')]
        if a!=0x5B:
            notes+=' 先0x7D捕获、0x7E轮询busy=0/valid=1；读回为冻结观察，不清源诊断。valid=0返回0不代表真实状态为0。混合域/异步保护观察CDC仍未闭环，见5.25。'
        add(a,n,desc,f,expr,'00H（接收端复位/valid=0）',notes=notes)
    for a,n,desc in [(0x7D,'snapshot_capture','捕获事件/状态读回'),(0x7E,'snapshot_status','快照busy/valid状态'),(0x7F,'snapshot_release','释放事件/状态读回')]:
        f=[reserved(7,2),field('busy',1,1,'1=四相握手未回到idle；轮询等待0。'),field('valid',0,0,'1=已接收有效快照；只有busy=0且valid=1才开始读取状态byte。')]
        note='不清诊断、测试镜像或CRC历史。'
        if a==0x7D:note+=' 仅快照idle时接受新捕获，清valid并发起握手；本命令响应反映动作前采样值，不是完成通知。'
        if a==0x7F:note+=' 立即撤valid，记录丢弃在途结果；不物理清零两份360bit数据；之后查询0x7E等待busy=0。'
        add(a,n,desc,f,'{6\'b0,snapshot_busy,snapshot_valid}','00H（FCL域reset）','R + capture event' if a==0x7D else ('R + release event' if a==0x7F else 'R'),notes=note)
    assert len(rows)==80 and len({r['addr'] for r in rows})==80
    return sorted(rows,key=lambda r:r['addr'])


def command_markdown():
    parts=[]
    for index,c in enumerate(COMMANDS,12):
        label=c['name'].lower().replace('_','-');code=c['code']
        target=(f"[RD_TEST0x{c['addr']:02X}](#{anchor(c['addr'])})" if c['addr'] is not None else '[完整RD_TEST Register Overview](#sec-rd-test-registers)')
        parts += [f'<a id="sec-command-{label}"></a>', '',f'#### 4.2.{index} {c["name"]}', '',
          '| Item | Definition |','| --- | --- |',
          f"| Code / frame | `C=5'b{code:05b} (0x{code:02X})`；`{{3'bxxx, D[7:0], 5'b{code:05b}, 1'b1}}` |",
          f"| Payload | {c['payload']} |",f"| 接受条件 | {c['condition']} |",
          f"| 当前RTL动作 | {c['effect']} |",f"| 复位/保持 | {c['lifecycle']} |",
          f'| 读回/寄存器 | {target}；写命令本身不启动SDO响应。 |' if c['addr'] is not None else f'| 读回/寄存器 | {target}；一个请求返回一个13bit SDO frame，数据bit0先行。 |',
          f"| 操作示例 | {c['example']} |",
          '| 来源/竞品 | `msc_pkg`、`msc_test_reg_bank`、`msc_test_readback/msc_slave_top`及对应功能模块；change_list v1.9。项目扩展，CJ955匹配N/A，不沿用旧TLE测试命令语义。 |',
          '| 验证边界 | 已有v51/v52相关模块/芯片用例归档；本次只补文档，未新增仿真；RD_TEST源端CDC与总线约束仍见5.25的OPEN项。 |','']
        if code==0x16:
            parts += ['| D | mode镜像 | scan请求变化 | fast请求变化 | functional / eFuse |',
                      '| --- | --- | --- | --- | --- |',
                      '| 26H | 26H | 置1 | 保持 | 0 / 0 |',
                      '| 27H | 27H | 保持 | 置1 | 0 / 0 |',
                      '| 28H | 28H | 保持 | 保持 | 0 / 1 |',
                      '| 29H | 29H | 保持 | 保持 | 1 / 0 |',
                      '| 其他 | 保持 | 保持 | 保持 | 保持 |','']
        if code==0x1D:
            parts += ['访问分组：0x00～0x17原始eFuse；0x20～0x27测试镜像；0x30～0x5A及0x5C冻结状态；0x5B独立CRC；0x7D捕获、0x7E状态、0x7F释放。未定义地址返回0。0x7D/7F响应中的状态取命令动作前的值，必须后续轮询0x7E。','']
    return '\n'.join(parts)


def register_markdown(rows):
    p=['<a id="sec-rd-test-registers"></a>','','### 4.3 工厂测试寄存器及RD_TEST地址窗口（当前RTL）','',
       '本节补齐新增功能的正式查阅入口：9条项目命令见[4.2 Command Overview](#sec-command-list)，全部80个已定义byte地址在下表可点击进入位域页。定义直接核对当前RTL，未从旧寄存器Excel虚构新行，也未修改workbook。','',
       '**地址空间必须区分：** 本节Address是`RD_TEST C=0x1D`的8bit payload；4.1的Address是标准寄存器虚拟索引，命令code又是第三种编码。例如RD_TEST0x20是unlock镜像，而4.1虚拟0x20是ECID1，二者不能混用。RD_TEST不能用通用“写地址”方式修改本节字段，测试镜像只能通过关联WR命令写。','',
       '**访问/复位约定：** 状态窗口先capture再轮询有效；只有0x5B历史位适用成功响应读清，其他状态读不清诊断。POR/RST与WR_RST区别、双360bit存储及源端混合域CDC OPEN项见[5.25](#sec-rd-test-snapshot)。以下Res均为固定0，原始eFuse未解释位保留实际数据，不擅自归零。','',
       '**旧项迁移：** 旧testreg/WR_TESTREG0x0E已删除；旧fuse_sc/WR_FUSE_SC0x1A改为[EFUSE_BANK](#sec-command-wr-efuse-bank)；旧sel_thres/WR_SEL_THRES0x1C改为[EFUSE_CONTROL](#sec-command-wr-efuse-control)。不要继续按旧TLE含义访问。','',
       '#### Register Overview','','| Register | Address | Reset | Access | Description |','| --- | --- | --- | --- | --- |']
    for r in rows:
        p.append(f"| [{r['register']}](#{anchor(r['addr'])}) | {r['address']} | {r['reset']} | {r['access']} | {r['description']} |")
    for idx,r in enumerate(rows,1):
        a=r['addr'];filename=f"{r['address']}_{r['register']}_bitfield.svg"
        p += ['', '<div style="page-break-before: always;"></div>','',f'<a id="{anchor(a)}"></a>','',
          f"#### 4.3.{idx} {r['register']} — {r['description']}",'',
          f"Address: **{a:02X}<sub>H</sub>**（RD_TEST payload）  <br>Reset value: **{r['reset']}**  <br>Access: **{r['access']}**",'',
          f"![{r['register']} bit field](./svgs/rd_test/{filename})",'',
          '| Field | Bits | Type | Description |','| --- | ---: | --- | --- |']
        for f in r['fields']:
            bits=str(f['msb']) if f['msb']==f['lsb'] else f"{f['msb']}:{f['lsb']}"
            p.append(f"| `{f['label']}` | {bits} | {f['type']} | {f['description']} |")
        p += ['',f"源数据：`{r['source']}`。",'',r['notes'],'']
        if r['write'] is not None:
            cmd=next(c for c in COMMANDS if c['code']==r['write'])
            p += [f"写入入口：[{cmd['name']}，C=0x{cmd['code']:02X}](#sec-command-{cmd['name'].lower().replace('_','-')})；读取入口：[RD_TEST](#sec-command-rd-test)，D=0x{a:02X}。",'']
    p += ['### 新增command/register文档验证边界','',
          '本节9个command、80个byte地址和8bit位域均与当前RTL交叉检查；SVG覆盖bit7～0且无重叠。原始eFuse24byte、测试镜像8byte、状态/CRC45byte和控制状态3byte共80个地址；这不表示新增80份独立8bit物理寄存器，很多地址是原始/组合/快照观察映射。','',
          'CJ955匹配N/A：这些命令与窗口来自项目changelist及用户确认，不能借用CJ955标准寄存器出处冒充其原生功能。标准MSC位序、SDO响应冻结及忙规则仍沿用既有实现；CDC/模拟/eFuse烧写/STA签核保持原有边界。没有因文档生成关闭任何OPEN项或增加新的动态PASS。','']
    return '\n'.join(p)


def main():
    source=REPORT.read_text()
    if '<a id="sec-rd-test-registers"></a>' in source:
        raise SystemExit('RD_TEST pages already exist; review/edit the existing pages instead of appending duplicates.')
    rows=registers()
    # Ensure the command encodings are checked against their actual package.
    pkg=(ROOT/'rtl/msc/msc_pkg.sv').read_text()
    for c in COMMANDS:
        m=re.search(r'\bCMD_'+c['name']+r"\s*=\s*5'h([0-9a-fA-F]+)",pkg)
        assert m and int(m[1],16)==c['code'],c
    ASSETS.mkdir(parents=True,exist_ok=True);SPECS.parent.mkdir(parents=True,exist_ok=True)
    for r in rows:
        (ASSETS/f"{r['address']}_{r['register']}_bitfield.svg").write_text(bitfield.generate(r))
    SPECS.write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n')
    # Replace deleted old item pages with one explicit migration notice while
    # keeping their anchors valid for existing report links.
    source=re.sub(r'<a id="sec-registers-79825-testreg"></a>[\s\S]*?(?=<div style="page-break-before: always;"></div>\n\n### 4.2 MSC Command List)',
       '<a id="sec-registers-79825-testreg"></a>\n<a id="sec-registers-79825-fuse-sc"></a>\n<a id="sec-registers-79825-sel-thres"></a>\n\n旧testreg/fuse_sc/sel_thres已删除；当前新增镜像与地址位定义见[4.3 Register Overview](#sec-rd-test-registers)，不再作为有效寄存器单独列页。\n\n',source,count=1)
    source=source.replace('### 4.2 MSC Command List','<a id="sec-command-list"></a>\n\n### 4.2 MSC Command List',1)
    for name in ('wr-testreg','wr-fuse-sc','wr-sel-thres'):
        source=re.sub(r'<a id="sec-command-'+name+r'"></a>\n\n#### 4.2.\d+[^\n]*\n\n[^\n]+\n\n','',source,count=1)
    for before,after in [(10,9),(11,10),(12,11)]:
        title={10:'RD_CONFIG',11:'RD_DATA',12:'RD_ECID'}[before]
        source=source.replace(f'#### 4.2.{before} {title}',f'#### 4.2.{after} {title}',1)
    source=source.replace('#### 4.2.15 Command verification and signoff boundary',
                          command_markdown()+'\n\n#### 4.2.21 Command verification and signoff boundary',1)
    for c in COMMANDS:
        source=source.replace(f"| {c['name']} |",f"| [{c['name']}](#sec-command-{c['name'].lower().replace('_','-')}) |",1)
    source=source.replace('Registers: 22 baseline entries；旧3个factory image已删除；新增测试镜像/RD_TEST地址见本轮function list及change_list。',
       'Registers: 22个标准baseline项。当前新增命令见[4.2 MSC Command List](#sec-command-list)，测试镜像及全部RD_TEST字节见[4.3 Register Overview](#sec-rd-test-registers)。旧3个factory image已删除。',1)
    marker='\n## 5. 设计\n';assert marker in source
    source=source.replace(marker,'\n'+register_markdown(rows)+'\n<div style="page-break-before: always;"></div>\n'+marker,1)
    # Retain backward links for removed command meanings, explicitly as aliases.
    notice='\n'.join(f'<a id="sec-command-{n}"></a>' for n in ('wr-testreg','wr-fuse-sc','wr-sel-thres'))
    source=source.replace('**旧项迁移：**',notice+'\n\n**旧项迁移：**',1)
    source=source.replace('### 2026-10-23 RD_TEST存储与CDC审查 function list',
       '### 2026-10-23 新增command/register文档补齐 function list（v54）\n\n'
       '| 文档更改 | 当前结果 | 来源/竞品与验证 |\n| --- | --- | --- |\n'
       '| 新命令逐项页 | [4.2](#sec-command-list)补齐9条扩展命令的frame/payload、授权、模式、复位、副作用、读回和示例；overview可点击跳转 | 当前msc_pkg/msc_test_reg_bank等RTL及change_list v1.9；项目扩展，CJ955 N/A |\n'
       '| 新寄存器与状态地址 | [4.3](#sec-rd-test-registers)补齐80个byte地址overview及逐项位域、访问/复位、关联写命令；80份外置SVG，bit7～0完整覆盖 | 源于RTL定义，未虚构或修改Excel；不是80份新增物理寄存器 |\n'
       '| 旧项与已知缺口 | 移除旧3寄存器/3命令独立页，保留迁移锚点；保留双360bit及CDC OPEN、单份hold未实施状态 | 仅更新文档/生成资产；无RTL/约束修改，无新仿真PASS |\n\n'
       '### 2026-10-23 RD_TEST存储与CDC审查 function list',1)
    row='| 54 | 2026-10-23 | xiaodafei | Complete 9 new command detail pages and 80 RD_TEST byte-register pages/bitfield SVGs; link overview entries, distinguish address spaces, replace obsolete test-item pages with migration notes; documentation only, CDC gaps and snapshot optimization remain open |\n'
    pos=source.index('\n\n### 2026-10-23 新增command/register')
    source=source[:pos]+'\n'+row.rstrip()+source[pos:]
    # Ensure user can navigate to the detailed definitions from test chapter.
    source=source.replace('**RD_TEST窗口与读取顺序**','**RD_TEST窗口与读取顺序**\n\n完整逐地址位定义见[4.3 Register Overview](#sec-rd-test-registers)，逐条命令操作见[4.2 Command Overview](#sec-command-list)。',1)
    source=source.replace('| `register-md-typora` | Generate Typora/PDF-friendly register Markdown and external SVG bitfield diagrams. |',
       '| `register-md-typora` | Generate Typora/PDF-friendly register Markdown and external SVG bitfield diagrams; v54 includes RTL-derived factory/RD_TEST register pages. |')
    REPORT.write_text(source)
    print(json.dumps(dict(command_details=len(COMMANDS),register_pages=len(rows),svg_count=len(rows),
                          state_expressions_from_rtl=45,report=str(REPORT)),ensure_ascii=False))


if __name__=='__main__':
    main()
