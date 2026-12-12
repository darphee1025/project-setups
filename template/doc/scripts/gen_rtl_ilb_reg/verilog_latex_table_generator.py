#!/usr/bin/env python3





#  Last Modified: Mon Apr  8 21:55:00 2024




import time
from register_definitions import *

from excel_parser import escape_latex

localtime = time.strftime("%Y-%m-%d %H:%M:%S",time.localtime())



def write_wr_bitbox(bitfields, start, length, downsize=True):
    """Write a bitbox latex sequency consuming length bits from bitfield. Return
    the remaining bitfield. If downsize is true, then try to shrink text to fit
    into smaller boxes

    """

    bitbox = ""
    # gray box string
    reserved = "\\color{lightgray}\\rule{\\width}{\\height}"

    # remaining bitfields to be processed after this calls returns
    remaining = []

    # keep track of the current bits we are handling. Using it we can spot
    # reserved/empty spaces and fill them with a gray box
    index = start
    # generation of bitboxes
    stop = start - length
    for bf in bitfields:
        name = bf['Bit field']
        position = bf['Bit Position']
        size = bf['Size']
        Acess = bf['Host Access Type']

        name = "\\tiny " + Acess
        #if downsize and size <= 2 and len(name) <= 3:
        #    name = "\\tiny " + Acess
        #elif downsize and size <= 8 and len(name) :
        #    name = r'\let\bw=\width\resizebox{\bw}{!}' + ('{~%s~}' % Acess)

        if position > index:
            print("""write_bitbox: field %s starts (%d) and ends (%d) outside
            above assigned range (start=%d, length=%d). This means the input
            data is most likely buggy.""" %
                  (name, position, (position + size), start, length),
                  file=sys.stderr)
            exit(-1)

        # truncate if field is too long. This happens if we try to output the
        # lower 16 bit of a 32-bit field
        if position + size > index:
            size = start - position

        # index and position disagree so we insert a gray box
        if (position + size < index) and (position + size > stop):
            bitbox += (" \\bitbox{%s}{%s}" %
                       (index - max(position + size, stop), reserved))
            index = max(position + size, stop)

        # adjust size so that we don't underflow
        if (position + size > stop):
            index = index - size
            size = min(size, position + size - stop)
            bitbox += (" \\bitbox{%s}{%s}" % (size, name))

        # we can't fully process these bitfields, save them
        if position < stop:
            remaining.append(bf)

    # fill the remaining bits with gray boxes
    if index > stop:
        bitbox += (" \\bitbox{%s}{%s}" % (index-stop, reserved))

    return (remaining, bitbox)

def write_rst_bitbox(bitfields, start, length, downsize=True):
    """Write a bitbox latex sequency consuming length bits from bitfield. Return
    the remaining bitfield. If downsize is true, then try to shrink text to fit
    into smaller boxes

    """

    bitbox = ""
    # gray box string
    reserved = "\\color{lightgray}\\rule{\\width}{\\height}"

    # remaining bitfields to be processed after this calls returns
    remaining = []

    # keep track of the current bits we are handling. Using it we can spot
    # reserved/empty spaces and fill them with a gray box
    index = start
    # generation of bitboxes
    stop = start - length
    for bf in bitfields:
        name = bf['Bit field']
        position = bf['Bit Position']
        size = bf['Size']
        Acess = bf['Host Access Type']
        Reset = bf['Reset Value']

        name = "\\tiny " + Reset
        #if downsize and size <= 2 and len(name) <= 3:
        #    name = "\\tiny " + Reset
        #elif downsize and size <= 8 and len(name) :
        #    name = r'\let\bw=\width\resizebox{\bw}{!}' + ('{~%s~}' % Reset)

        if position > index:
            print("""write_bitbox: field %s starts (%d) and ends (%d) outside
            above assigned range (start=%d, length=%d). This means the input
            data is most likely buggy.""" %
                  (name, position, (position + size), start, length),
                  file=sys.stderr)
            exit(-1)

        # truncate if field is too long. This happens if we try to output the
        # lower 16 bit of a 32-bit field
        if position + size > index:
            size = start - position

        # index and position disagree so we insert a gray box
        if (position + size < index) and (position + size > stop):
            bitbox += (" \\bitbox{%s}{%s}" %
                       (index - max(position + size, stop), reserved))
            index = max(position + size, stop)

        # adjust size so that we don't underflow
        if (position + size > stop):
            index = index - size
            size = min(size, position + size - stop)
            bitbox += (" \\bitbox{%s}{%s}" % (size, name))

        # we can't fully process these bitfields, save them
        if position < stop:
            remaining.append(bf)

    # fill the remaining bits with gray boxes
    if index > stop:
        bitbox += (" \\bitbox{%s}{%s}" % (index-stop, reserved))

    return (remaining, bitbox)

def write_bitbox(bitfields, start, length, downsize=True):
    """Write a bitbox latex sequency consuming length bits from bitfield. Return
    the remaining bitfield. If downsize is true, then try to shrink text to fit
    into smaller boxes

    """

    bitbox = ""
    # gray box string
    reserved = "\\color{lightgray}\\rule{\\width}{\\height}"

    # remaining bitfields to be processed after this calls returns
    remaining = []

    # keep track of the current bits we are handling. Using it we can spot
    # reserved/empty spaces and fill them with a gray box
    index = start
    # generation of bitboxes
    stop = start - length
    for bf in bitfields:
        name = bf['Bit field']
        position = bf['Bit Position']
        size = bf['Size']

        #name = r'\let\bw=\width\resizebox{\bw}{!}' + ('{~%s~}' % name)
        if downsize and size <= 2 and len(name) <= 3:
            name = "\\tiny " + name
        elif downsize and len(name) > 2*size :
            name = r'\let\bw=\width\resizebox{\bw}{!}' + ('{~%s~}' % name)
        else:
            name = "\\tiny " + name

#        elif downsize and size <= 4 and len(name) <= 4:
#            if(len(name)<=4):
#                name = "\\tiny " + name
#            else:
#                name = r'\let\bw=\width\resizebox{\bw}{!}' + ('{~%s~}' % name)

        if position > index:
            print("""write_bitbox: field %s starts (%d) and ends (%d) outside
            above assigned range (start=%d, length=%d). This means the input
            data is most likely buggy.""" %
                  (name, position, (position + size), start, length),
                  file=sys.stderr)
            exit(-1)

        # truncate if field is too long. This happens if we try to output the
        # lower 16 bit of a 32-bit field
        if position + size > index:
            size = start - position

        # index and position disagree so we insert a gray box
        if (position + size < index) and (position + size > stop):
            bitbox += (" \\bitbox{%s}{%s}" %
                       (index - max(position + size, stop), reserved))
            index = max(position + size, stop)

        # adjust size so that we don't underflow
        if (position + size > stop):
            index = index - size
            size = min(size, position + size - stop)
            bitbox += (" \\bitbox{%s}{%s}" % (size, name))

        # we can't fully process these bitfields, save them
        if position < stop:
            remaining.append(bf)

    # fill the remaining bits with gray boxes
    if index > stop:
        bitbox += (" \\bitbox{%s}{%s}" % (index-stop, reserved))

    return (remaining, bitbox)

def write_reg_item(bitfield):
    """Write a single reg item description.
    Like this
    \regitem{Bit 15-0}{MF}{R}{Current DCO multiplication factor value bitfield}
    """
    size = bitfield['Size']
    position = bitfield['Bit Position']
    bitrange = "RANGE ERROR"
    if size == 1:
        bitrange = "Bit %d" % position
    else:
        bitrange = "Bit %d - %d" % (position + size - 1, position)

    name = bitfield['Bit field']
    access = bitfield['Host Access Type']
    description = bitfield['Description']
    reset       =bitfield['Reset Value']
    return ("\\regitem{%s}{%s}{%s}({%s}) {%s}" %
            (bitrange, name, access,reset,description))

def write_reg_doc(regname, bitfields, address=0, reset_value=0,table_name="NO NAME"):
    """Write register documentation in latex to stream. Generates 32-bit register
    overview split into 2 x 16-bit slices."""
 
    remaining, upper_bitbox = write_bitbox(bitfields, 32, 16)
    _, lower_bitbox         = write_bitbox(remaining, 16, 16)

    remaining, wr_upper_bitbox = write_wr_bitbox(bitfields, 32, 16)
    _, wr_lower_bitbox         = write_wr_bitbox(remaining, 16, 16)

    remaining, rst_upper_bitbox = write_rst_bitbox(bitfields, 32, 16)
    _, rst_lower_bitbox         = write_rst_bitbox(remaining, 16, 16)

    reg_items = ""
    for bf in bitfields:
        reg_items += ('  ' + write_reg_item(bf) + '\n')
    reg_items = reg_items[:-1]

    print("""
\\regdoc{0x%02X}{0x%02X}{%s(0x%02X)}{
  \\begin{bytefield}[endianness=big,bitwidth=2.5em]{16}
    \\bitheader{0-15} \\\\
   %s \\\\
   %s \\\\
   %s 
  \\end{bytefield}
}{
%s
}{
%s          
}
""" % (address, reset_value, regname,address,lower_bitbox,wr_lower_bitbox,rst_lower_bitbox, reg_items,table_name))

    # for k, v in upper_reg.items():
    #     lower_bitbox += (" \\bitbox{%s}{%s}" % (size, fieldname))

def write_reg_entry(reg_entry, base_address=0):
    name, attrs = reg_entry
    address  = '0x%02X' % ((int(attrs['Address'], 16) + base_address) & 0xFF)
    reset    = '0x%02X' % (int(attrs['Default Value'], 16) & 0xFF)
    reg_type = attrs['Register Type']
    size = str(attrs['Size'])
    access = attrs['Host Access Type']
    description = escape_latex(attrs['Description'])

    return ("%s & \\texttt{%s} & %s & \\texttt{%s} & %s\\\\"
            % (name, address, access, reset, description))

def write_reg_table(reglist, table_name="NO NAME", base_address=0):
    """Write register overview table in latex to stream."""
    regs = ""
    for reg in reglist:
        regs += '  ' + write_reg_entry(reg, base_address) + '\n'
        regs += '  \\hline\n'
    regs = regs[:-1]

    # Understand that there is a reason this looks like this. The output is
    # good.
    print(r"""
\\subsection{%s Registers}
\label{%s}
{\\small
\\begin{tabularx}{\\textwidth}{|l|l|l|l|X|}
  \\hline
  \\textbf{Name} & \\textbf{Address}  & \\textbf{Access} & \\textbf{Default} & \\textbf{Description} \\\\
  \\hline
%s
  \\caption{%s}
\\end{tabularx}
}
""" % (table_name,table_name,regs, table_name))
    return

required_macros = r"""
%
% Make also sure you use the ltablex package to split tables that are too long
%
\newcommand{\regdoc}[5]{
  \subsection{#3}
  \textbf{Address:} \texttt{#1}\\%
  \textbf{Reset Value:} \texttt{#2}\\%
  \begin{center}
    #4
  \end{center}
  \begin{enumerate}[leftmargin=20mm]
    #5
  \end{enumerate}
}

\newcommand\regitem[4]{%
  \item[\texttt{#1}] \textbf{#2} \textit{(#3)} #4
}
"""
