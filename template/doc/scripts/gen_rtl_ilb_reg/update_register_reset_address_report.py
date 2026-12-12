#!/usr/bin/env python3
"""Apply the existing Register 79825 reset/header style to all extension pages.

Address displays the MSC command code, while selectors stay separate. This
script intentionally updates documentation/assets/spec metadata only.
"""
from pathlib import Path
import html
import json
import re
import shutil

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT/'doc/outputs/JWQ79825_design_report/JWQ79825_design_report.md'
SPECS = REPORT.parent/'specs/rd_test_registers.json'
ASSETS = REPORT.parent/'svgs/registers_79825'


def hx(value):
    return f'0x{value:02X}'


def reset_header(r):
    a = r['addr']
    if a <= 0x17:
        return 'OTP'
    if a == 0x5B:
        return 'MIXED'
    return '00<sub>H</sub>'


def reset_details(r):
    a = r['addr']
    if a <= 0x17:
        return [
            '**Scope:** `[7:0]`为一个原始OTP byte；不是软件可复位配置寄存器。',
            f'**Source:** 原始eFuse`[{8*a+7}:{8*a}]`，global byte `{hx(a)}`，经`u_test_efuse_sync`两级FCL采样。',
            '**POR / external RST:** 不擦除或改写OTP内容；FCL域reset会暂时把数字采样链清为0，复位释放后再随FCL重新取得源数据。',
            '**MSC WR_RST / read:** 不清OTP，也不因读取执行烧写或CRC历史读清；CRC历史读清地址仅为RD_TEST0x5B。',
            '**Reset interpretation:** 页头OTP指真实数据来源，不保证PAD/FCL复位后的第一个瞬间已返回OTP值；须等待加载及FCL采样稳定。',
            '**Priority:** 对数字采样链，FCL reset优先于采样；对OTP宏，无该数字reset优先级或固定00H复位值。',
        ]
    if 0x20 <= a <= 0x27:
        scope = {
            0x20:'只存一个`authorized_o` flag；读回`[7:0]`是25H或00H的组合镜像，不是8bit密码存储。',
            0x21:'`mode_o[7:0]`及独立scan/fast/functional/eFuse请求；mode byte只反映最后有效模式码。',
            0x22:'`digital_mux_o[6:0]`；读回bit7恒0，不是需要单独复位的存储位。',
            0x23:'`analog_mux_o[5:0]`；读回[7:6]恒0。',
            0x24:'IDDQ bit6和clamp选择[4:0]；bit7、bit5恒0，dis_deglitch本轮仍未实现。',
            0x25:'`bank_o[7:0]`，eFuse bank请求镜像。',
            0x26:'`data_o[7:0]`，eFuse编程data请求镜像。',
            0x27:'`control_o[4:0]`={power,fire,program,read,test}；[7:5]恒0。',
        }[a]
        exit_behavior = {
            0x20:'模式切换及factory输入下降均不撤销已取得授权。',
            0x21:'有效模式写更新mode/functional/eFuse选择；scan/fast置位后独立保持，不因后写另一个模式自动清零。',
            0x22:'退出functional保留选择，但debug输出复用立即失效；再次进入使用原选择。',
            0x23:'退出functional保留镜像，但analog mux物理输出门控为0。',
            0x24:'退出functional保留镜像，IDDQ/clamp作用被门控；不能把门控失效等同于镜像清零。',
            0x25:'退出eFuse保留bank镜像，实际宏接口输出门控为0。',
            0x26:'退出eFuse保留data镜像，实际宏接口输出门控为0。',
            0x27:'有效mode命令离开eFuse时清control=00H；factory输入下降本身不清control。',
        }[a]
        priority = '异步test_rst_n复位 > 满足条件的命令更新 > 保持。'
        if a == 0x27:
            priority = '异步test_rst_n复位 > 有效离开eFuse模式清零 > eFuse control写入 > 保持。'
        if a in (0x25,0x26):
            priority += ' 旧control[3]=1时阻止bank/data写；必须先写control撤fire。'
        return [
            '**Scope:** '+scope,
            '**Reset source:** `msc_test_reg_bank.rst_ni=test_rst_n`，由POR或经确认的外部RST产生，FCL域异步断言、同步释放；不是MSC WR_RST。',
            '**Reset result:** 对应存储清零，读回00H；保留位恒0。模式请求/授权按各自flag清零，不依赖新的MSC frame。',
            '**MSC WR_RST / read:** 保留镜像和已授权请求；普通RD_TEST读不清该镜像。',
            '**Mode / factory behavior:** '+exit_behavior,
            '**Priority:** '+priority,
            '**Source:** `msc_test_reg_bank`的逐寄存器always_ff；组合镜像及实际输出门控须分别解释。',
        ]
    if a == 0x5B:
        return [
            '**Scope:** bit1=`crc_err_st`历史，bit0=`crc_err`实时，[7:2]恒0；该byte不是统一复位/读清的8bit寄存器。',
            '**History reset source/result:** `efuse_crc_check.por_ni=0`清源端历史为0；外部RST及MSC WR_RST保留源端历史。',
            '**Live source:** `load_done && (calculated_crc != efuse_data[191:184])`，是组合电平，无独立复位寄存器；load_done=0时为0。',
            '**FCL sampling reset:** `crc_meta_q/crc_fcl_q`由test_rst_n清零；外部RST后读回可短暂为0，重新采样后会恢复仍保留的源端历史，不能据此认为历史已清。',
            '**Read-clear:** 只有已接受0x5B的完整响应成功发送后才提出保持型clear请求；中止或忙拒绝不提交读清。读清不解除实时错误，不清18路输出诊断。',
            '**Priority:** 源端POR > 同步后有效错误置位 > 新到达的读清请求 > 历史保持；持续错误时历史位允许保持1。',
            '**Snapshot / release:** 0x5B绕过snapshot valid，从独立FCL采样状态返回；0x7F释放快照不清CRC历史。',
        ]
    if a in (0x7D,0x7E,0x7F):
        action = {
            0x7D:'只在快照idle时接受新捕获，清valid并置request；响应中的busy/valid是本命令动作前采样值，须后续轮询0x7E。',
            0x7E:'只查询当前busy/valid，不触发捕获或释放；等待busy=0且valid=1后再读状态窗口。',
            0x7F:'撤valid并标记丢弃在途结果；不把两份360bit数据清零，也不强制busy立即为0，握手仍需返回idle。',
        }[a]
        return [
            '**Scope:** bit1=busy=`request_q || ack_sync_q`为组合状态；bit0=valid为FCL寄存器；[7:2]恒0。',
            '**FCL reset source/result:** `msc_test_snapshot.rst_ni=fcl_rst_n`清request、ack接收同步级、discard、valid及FCL snapshot；返回状态00H。功能模式下来源为POR/确认RST，scan时遵循cru复位选择。',
            '**Source-domain reset:** 原始POR单独清source_hold_q及源端同步/ack；外部RST不能解释为源端hold也已清零。',
            '**MSC WR_RST:** 不作为此模块reset，不释放现有快照、不清测试镜像或CRC历史。',
            '**Address action:** '+action,
            '**Priority:** FCL reset优先；valid的释放/新接受捕获优先于ack置有效；busy由握手标志计算，不是可独立软件清零的存储位。',
        ]
    return [
        '**Scope:** 本byte属于360bit状态镜像；Res位恒0。说明中的00H是FCL接收侧/无效读回状态，不是被观察源的统一复位值。',
        f'**Source:** 捕获时的`{r["source"]}`，由源端source_hold_q保持，再接收到FCL snapshot_o；来源可能含异步或FCL域分支。',
        '**POR:** 原始POR清源端source_hold_q；经FCL reset链同时清snapshot_o和valid，状态窗口返回00H。',
        '**External RST:** 清FCL侧snapshot_o/valid并取消本侧握手；源端hold仅受POR，不能声明RST把两份存储同时清零；后续须重新捕获。',
        '**MSC WR_RST / read:** 不释放或改写已冻结快照；WR_RST可改变部分被观察的实时诊断源，但不回写已完成的快照。普通读取不清源诊断。',
        '**Capture / release:** 新接受捕获先清valid，握手完成后替换数据；release只撤valid/丢弃在途结果，不物理清两份数据。valid=0统一返回0。',
        '**Priority:** 源端POR > 新捕获 > hold；FCL reset > 已确认接收 > hold。有效性另按reset > release/新捕获 > 接收置有效处理。',
        '**CDC limit:** 同步后观察/短事件语义和保持总线路径约束仍见5.25的OPEN项；复位说明和读取通过不代表已完成亚稳态签核。',
    ]


def header(name, comment, address, reset):
    # Match the existing two-column register page, allowing narrow export pages
    # to wrap instead of overlapping the comment and metadata.
    return f'''<div style="font-family: Arial, Helvetica, sans-serif; color: #000;">
  <div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; margin-bottom: 24px; flex-wrap: wrap;">
    <div style="flex: 1; min-width: 220px;">
      <div style="font-size: 21px; font-weight: 700; margin-bottom: 18px;">{html.escape(name)}</div>
      <div style="font-size: 21px;">Comment: {html.escape(comment)}</div>
    </div>
    <div style="font-size: 21px; line-height: 1.65; min-width: 270px;">
      <div style="display: flex; justify-content: space-between; gap: 40px;">
        <span>Address:</span><span>{address}</span>
      </div>
      <div style="display: flex; justify-content: space-between; gap: 40px;">
        <span>Reset value:</span><span>{reset}</span>
      </div>
    </div>
  </div>
</div>'''


def read_text(command, data, label=None):
    text=f'Read command: **{hx(command)}**'
    if label:
        text+=f'（{label}）'
    text+=f'；Read select / byte: **{data}**。'
    return text


def main():
    s=REPORT.read_text()
    if '| 56 | 2026-10-23 |' in s:
        raise SystemExit('v56 reset/address pages already applied; edit existing output instead of duplicating.')
    rows=json.loads(SPECS.read_text());byaddr={r['addr']:r for r in rows}
    pages=list(re.finditer(r'^#### 4\.1\.(\d+) ([^\n]+)\n',s,re.M));assert len(pages)==102
    std_names=['conreg1','conreg2','conreg3','conreg4','outreg','out1516']+[f'diareg{i}' for i in range(1,8)]+['identreg']+[f'ecid{i}' for i in range(1,9)]
    image_re=re.compile(r'!\[([^\]]*)\]\(([^)\n]+)\)')
    meta={}; replacements=[];ASSETS.mkdir(parents=True,exist_ok=True)
    for i,m in enumerate(pages):
        stop=pages[i+1].start() if i+1<len(pages) else s.index('<a id="sec-command-list"></a>',m.end())
        block=s[m.end():stop];img=image_re.search(block);assert img
        oldimage=(REPORT.parent/img[2]);assert oldimage.exists()
        if i<22:
            name=std_names[i]
            if i<4:
                code=[1,2,4,13][i];read_code=0x10;mask=1<<(7-i)
                selector=f'CD{7-i}=1 / D={hx(mask)}';role='WR';address=hx(code);suffix=name
            elif name=='outreg':
                code=None;read_code=0x1D;selector='D=0x43 / 0x44（clk_int功能域快照）';role='DATA';address='DATA / SB=0';suffix=name
            elif name=='out1516':
                code=7;read_code=0x10;selector='CD3=1 / D=0x08';role='WR';address=hx(code);suffix=name
            elif name.startswith('diareg'):
                ch=int(name[6:]);code=read_code=0x13;selector=f'CD{8-ch}=1 / D={hx(1<<(8-ch))}';role='RD_DATA';address=hx(code);suffix=f'cd{1<<(8-ch):02X}_{name}'
            elif name=='identreg':
                code=read_code=0x13;selector='CD0=1 / D=0x01';role='RD_DATA';address=hx(code);suffix='cd01_identreg'
            else:
                ecid=int(name[4:]);code=read_code=0x15;selector=f'CD{8-ecid}=1 / D={hx(1<<(8-ecid))}';role='RD_ECID';address=hx(code);suffix=f'cd{1<<(8-ecid):02X}_{name}'
            block,count=re.subn(r'(<span>Address:</span><span>)[^<]*(</span>)',lambda match:match[1]+address+match[2],block,count=1);assert count==1
            block=block.replace('Comment: MSC virtual index; physical access uses MSC command/select bits', 'Comment: MSC command-code view; read selector is listed separately')
            at=block.index('**Reset / clear source behavior:**')
            block=block[:at]+read_text(read_code,selector)+'\n\n'+block[at:]
            block=block.replace('this is an MSC virtual index, not a memory-mapped bus address.','Address displays the MSC command code, not a memory-mapped bus address; read selectors are listed separately.')
            if name=='outreg':
                block=block.replace('| Read | No `RD_CONFIG` selector and no normal SDO readback for OUTREG. |', '| Read | No `RD_CONFIG` selector；[RD_TEST0x43/0x44](#sec-rd-test-43)读取clk_int功能域的冻结镜像，需capture/valid，不是同一时刻FCL原始寄存器的直接读取。 |')
            anchor='sec-registers-79825-'+name
        else:
            preceding_anchor=s[s.rfind('<a id=',0,m.start()):m.start()]
            a=int(re.search(r'<a id="sec-rd-test-([0-9a-f]{2})"></a>',preceding_anchor)[1],16)
            r=byaddr[a];name=r['register'];code=r['write'] if r['write'] is not None else 0x1D
            read_code=0x1D;selector=f'D={hx(a)}';role='WR' if r['write'] is not None else 'RD_TEST';address=hx(code);suffix=f'd{a:02X}_{name}';anchor=f'sec-rd-test-{a:02x}'
            start_table=block.index('| Field | Bits | Type | Description |');table_end=block.index('\n\n',start_table)
            field_table=block[start_table:table_end]
            # Preserve inter-page anchors and migration notes after this byte's body.
            boundaries=[block.find(marker,img.end()) for marker in (
                '<div style="page-break-before: always;"></div>',
                '#### 新增command/register文档验证边界')]
            tail_start=min((position for position in boundaries if position>=0),default=-1)
            assert tail_start>=0,(a,'tail boundary')
            tail=block[tail_start:]
            lifecycle=reset_details(r);r['reset_behavior']=lifecycle
            desc=header(name,r['description']+'；Address为MSC command code',address,reset_header(r))
            desc+='\n\n'+read_text(0x1D,selector,'RD_TEST')+'\n\n'
            desc+='**Access:** '+r['access']+'。'
            if r['write'] is not None:
                desc+=f' 关联写命令C={hx(code)}；RD_TEST地址本身只用于读回。'
            desc+='\n\n**Reset / clear source behavior:**\n\n'+'\n'.join('- '+t for t in lifecycle)
            desc+='\n\n'+img[0]+'\n\n'+field_table+'\n\n##### Command details\n\n| Item | Detail |\n| --- | --- |\n'
            desc+=f'| Read | [RD_TEST](#sec-command-rd-test)，C=0x1D，{selector}；每次返回一个冻结byte。 |\n'
            if r['write'] is not None:
                cmd={0x14:'wr-test-unlock',0x16:'wr-test-mode',0x17:'wr-test-dig-mux',0x18:'wr-test-analog-mux',0x19:'wr-test-others',0x1A:'wr-efuse-bank',0x1B:'wr-efuse-data',0x1C:'wr-efuse-control'}[code]
                desc+=f'| Write | [关联写命令C={hx(code)}](#sec-command-{cmd})；payload及授权条件以对应command详情为准，不是按读回byte地址写入。 |\n'
            else:
                desc+='| Write | 无按地址直接写入；0x7D/0x7F为RD_TEST访问产生控制事件的特例。 |\n'
            desc+='| Source | `'+r['source']+'`。 |\n| Side effect / lifecycle | '+r['notes']+' |\n'
            if a in (0x7D,0x7F):
                desc+='| Completion | 响应状态为动作前采样值；使用RD_TEST0x7E查询完成，不用该命令本次返回值判断新动作已结束。 |\n'
            desc+='\n'+tail
            block='\n'+desc
            value='OTP' if a<=0x17 else ('MIXED' if a==0x5B else '00H')
            r.update(command_code=code,read_command_code=0x1D,read_data=a,
                     write_command_code=r['write'],address=f'{code:02X}H',
                     reset_header=reset_header(r),reset=value)
            if a<=0x17:r['fcl_sampling_reset']='00H'
        prefix=f'{code:02X}H' if code is not None else 'DATA_SB0'
        filename=f'{prefix}_{suffix}_bitfield.svg';newimage=ASSETS/filename
        if oldimage.resolve()!=newimage.resolve():shutil.copyfile(oldimage,newimage)
        block=image_re.sub(lambda match:f'![{match[1]}](./svgs/registers_79825/{filename})',block,count=1)
        if i>=22:byaddr[a]['image']=f'./svgs/registers_79825/{filename}'
        replacements.append((m.end(),stop,block))
        meta[anchor]=dict(name=name,code=code,read_code=read_code,selector=selector,role=role,image=filename)
    for start,stop,text in reversed(replacements):s=s[:start]+text+s[stop:]
    # Update the common overview Address, keeping selectors out of that column.
    ov=s.index('| Register | Address | Reset | Reset Source | Access | Description |')
    end=s.index('<a id="sec-registers-79825-conreg1"></a>',ov)
    table=s[ov:end];lines=[]
    for line in table.splitlines():
        match=re.match(r'^\| \[([^\]]+)\]\(#([^)]+)\) \|',line)
        if match:
            data=meta[match[2]];cells=line.split('|');cells[2]=' '+(hx(data['code']) if data['code'] is not None else 'DATA / SB=0')+f'（{data["role"]}） '
            if match[2].startswith('sec-rd-test-'):
                a=int(match[2][-2:],16);cells[3]=' '+byaddr[a]['reset']+' '
            cells[-2]=cells[-2].rstrip()+f'<br>读：C={hx(data["read_code"])}, {data["selector"]} '
            line='|'.join(cells)
        lines.append(line)
    s=s[:ov]+'\n'.join(lines)+'\n\n'+s[end:]
    old='**Address列说明：** 标准项仍使用既有虚拟索引；新增项标注`WR C=命令码 / RD_TEST D=读地址`或`RD_TEST D=读地址`。命令码、标准虚拟索引和RD_TEST地址是不同编码，数值相同不代表同一寄存器。新增寄存器的关联写命令同时列在各正文页头。'
    assert old in s
    s=s.replace(old,'**Address列说明：** 主Address统一显示MSC command code：可写配置/测试寄存器优先显示写命令码；只读DIAREG/ECID/RD_TEST页显示对应读命令码。每页另列Read command及CD选择或RD_TEST byte地址；Overview的Description同时列出读选择值。OUTREG通过DATA frame写入，没有command code，明确标为`DATA / SB=0`，不虚构数值地址。原Excel虚拟索引不再作为本文主Address显示，协议和OTP字节映射未改变。',1)
    s=s.replace('**地址空间必须区分：** 以下新增页的Address是`RD_TEST C=0x1D`的8bit payload；前22个标准项使用既有寄存器虚拟索引，命令code又是第三种编码。例如RD_TEST0x20是unlock镜像，而标准寄存器虚拟0x20是ECID1，二者不能混用。RD_TEST不能用通用“写地址”方式修改本节字段，测试镜像只能通过关联WR命令写。',
      '**地址空间必须区分：** 页头Address现在是MSC command code。RD_TEST的D是另列的byte地址，RD_CONFIG/RD_DATA/RD_ECID的D是选择mask；两者不能互换。例如ECID7的Address=0x15、CD1/D=0x02，OTP来源global byte=0x11；digital_mux的Address=0x17，读回用C=0x1D、D=0x22。RD_TEST不能用通用“写地址”方式修改镜像。',1)
    revision='| 56 | 2026-10-23 | xiaodafei | Match all added register pages to the existing reset/clear header and Command details style; display MSC command codes as Address with selectors/byte addresses separate; retain DATA SB=0 exception, mixed CRC/OTP/snapshot reset distinctions; documentation only |'
    pos=s.index('\n\n### 2026-10-23 Register 79825统一目录');s=s[:pos]+'\n'+revision+s[pos:]
    record='''### 2026-10-23 寄存器复位格式与command-code Address function list（v56，仅文档）

| 更改 | 当前结果 | 来源/竞品与验证 |
| --- | --- | --- |
| 复位说明补齐 | 80个新增页采用与标准页相同的双栏header、Reset / clear source behavior分项列表及Command details；按字段区分POR/RST/WR_RST/读取/模式退出及优先级 | 当前msc_test_reg_bank/msc_test_snapshot/efuse_crc_check/msc_slave_top RTL；不改变功能或关闭CDC OPEN项 |
| Address按command code显示 | 102项Overview和正文统一；ECID用0x15，新测试可写项用0x14/0x16～0x1C，RD_TEST只读页用0x1D；CD/D另列；OUTREG明确为DATA/SB=0 | 命令值来自msc_pkg及译码，显示约定为项目文档选择；非新增CJ955功能，功能匹配N/A |
| 位域资产与引用 | 外置SVG以主command code及独立selector/byte组成文件名；位域内容保持，既有链接锚点保持 | 本轮只改报告、spec元数据和SVG引用/副本；不改RTL或Excel，不新增动态PASS |

'''
    pos=s.index('### 2026-10-23 Register 79825统一目录');s=s[:pos]+record+s[pos:]
    REPORT.write_text(s);SPECS.write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(dict(register_pages=102,new_reset_pages=80,address_convention='MSC command code',data_exception='OUTREG / SB=0',metadata=meta),ensure_ascii=False))


if __name__=='__main__':
    main()
