#!/usr/bin/env python3
# Register definitions and constants

reg_addr_size = 8
reg_data_size = 8

interface_sys = "`jwq79803"

# Access type sets for O(1) lookup
wr_np_list = frozenset(['R/W/NP', 'W/R/NP'])
w1c_list   = frozenset(['W1C'])
w0c_list   = frozenset(['W0C'])

wc_list    = frozenset(['WC', 'wc'])

wo_list    = frozenset(['W', 'WO', 'w', 'wo'])

rmw_list   = frozenset(['RMW', 'rmw'])
ro_list    = frozenset(['RO', 'R', 'r'])
rc_list    = frozenset(['RC', 'rc'])
rwc_list   = frozenset(['RWC', 'rwc'])
wr_list    = frozenset(['R/W', 'RW', 'WR', 'W/R', 'W/R/NP', 'R/W/NP', 'rw'])

res_list   = frozenset(['reserved', 'Reserved', 'Res'])


def is_reserved_field(field):
    """Recognize explicit workbook placeholders; retain functional named fields."""
    name = field['Bit field'].lower()
    description = field['Description'].strip().lower()
    return (name in {'res', 'reserved'} or '_unspecified_' in name or
            ('_rsv' in name and ('reserved' in description or '保留' in description)))
