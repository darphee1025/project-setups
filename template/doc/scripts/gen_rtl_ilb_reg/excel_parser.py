#!/usr/bin/env python3
# Last Modified: Mon Apr  8 21:55:00 2024

import pandas as pd
import sys
from pandas import DataFrame


def parse_yaml(file_name):
    """Parse yaml IP documentation format into internal representation suitable for
    generating documentation."""
    pass


def escape_latex(s):
    """
    Escape characters that are special in latex.
    http://stackoverflow.com/a/16264094/2570866
    :param text: a plain text message
    :return: the message escaped to appear correctly in LaTeX
    """
    # Treat empty/NaN cells (read as float by pandas) as an empty string.
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return ""
    s = str(s)
    # Currently no escaping is applied; extend CHARS if needed.
    CHARS = {}
    return "".join([CHARS.get(char, char) for char in s])


def parse_yes(value):
    """Return True only when an optional spreadsheet flag explicitly says Yes."""
    if value is None or pd.isna(value):
        return False
    return str(value).strip().casefold() == 'yes'


def parse_excel_intf(file_name, verbose=False):
    xls = pd.ExcelFile(file_name)
    sheets = pd.read_excel(xls, None)
    expected_intftop_keys = ['IP Pin Name', 'AC Scan value', 'Lbist Value', 'Deglitch', 'Description']

    try:
        intftop = sheets['dig_top_rell.0.0']

        for expected in expected_intftop_keys:
            if expected not in intftop:
                print('parse_excel: intftop is missing key/column ' + expected,
                      file=sys.stderr)
                exit(-1)

        intftop_tmp = intftop.set_index('IP Pin Name', verify_integrity=True).T.to_dict()
        intftop_normalized = sorted(intftop_tmp.items(), key=lambda item: item[0])
        return intftop_normalized

    except Exception as e:
        if verbose:
            print(f"Error parsing Excel: {e}", file=sys.stderr)
        return None


def parse_excel(file_name, verbose=False):
    """Parse IP documentation Excel sheets into an internal representation
    suitable for generating documentation."""
    xls = pd.ExcelFile(file_name)
    sheets = pd.read_excel(xls, None)

    expected_reglist_keys = ['Address', 'Default Value', 'Description',
                             'Host Access Type', 'Register Name',
                             'Register Type', 'Size']

    expected_regmap_keys = ['Bit Position', 'Bit field', 'Description',
                            'Host Access Type', 'Register', 'Reset Value',
                            'Size', 'Bit Range', 'Field Range', 'Address']

    try:
        reglist = sheets['IPREGLIST_rel1.0.0']
        regmap = sheets['IPREGMAP_rel1.0.0']
    except KeyError as e:
        print('parse_excel: sheet ' + str(e) + ' does not exist in ' +
              file_name, file=sys.stderr)
        exit(-1)

    # Sanity checks on sheets (only warn for missing optional keys)
    for expected in expected_reglist_keys:
        if expected not in reglist:
            print('parse_excel: reglist is missing key ' + expected,
                  file=sys.stderr)
            exit(-1)

    for expected in expected_regmap_keys:
        if expected not in regmap:
            print('parse_excel: regmap is missing key/column ' + expected,
                  file=sys.stderr)
            exit(-1)

    # Aggressively remove empty rows (marked with nan), but keep rows whose
    # only empty cell is 'Description'. An empty description is just an empty
    # comment and must not drop the register/bitfield from the output.
    # Only columns consumed by the RTL model are mandatory. Spreadsheet helper
    # columns such as "Reset Reg bin Value" and "Reset bit bin Value" may be
    # intentionally empty (for example, the 0xB0-0xCF efuse readback rows) and
    # must not cause valid register fields to be dropped.
    optional_cols = {'Description', 'Ports Output', 'Field Range'}
    essential_cols = [
        column for column in expected_regmap_keys
        if column not in optional_cols
    ]
    regmap = regmap.dropna(how='all', subset=essential_cols)
    missing = regmap[essential_cols].isna()
    if missing.any().any():
        row_index = missing.any(axis=1).idxmax()
        columns = missing.columns[missing.loc[row_index]].tolist()
        raise ValueError(f"{file_name}: incomplete field at Excel row {row_index + 2}: {columns}")
    # Deleting rows makes holes in the index. Refresh the index.
    regmap = regmap.reset_index(drop=True)

    reglist_dict = DataFrame.to_dict(reglist)
    regmap_dict = DataFrame.to_dict(regmap)

    # Group by register name
    regmap_normalized = {}
    size = len(regmap_dict['Register'])
    for i in range(size):
        key = escape_latex(regmap_dict['Register'][i])
        value = {
            'Bit field': escape_latex(regmap_dict['Bit field'][i]),
            'Bit Position': int(regmap_dict['Bit Position'][i]),
            'Size': int(regmap_dict['Size'][i]),
            'Host Access Type': regmap_dict['Host Access Type'][i],
            'Reset Value': regmap_dict['Reset Value'][i],
            'Description': escape_latex(regmap_dict['Description'][i]),
            'Bit Range': regmap_dict['Bit Range'][i],
            'Address': regmap_dict['Address'][i],
            # Backward compatible: a missing/empty column means no output port.
            'Ports Output': parse_yes(
                regmap_dict.get('Ports Output', {}).get(i)
            ),
        }

        # Determine Field Range based on Size
        if value['Size'] == 1:
            value['Field Range'] = ''
        elif pd.isna(regmap_dict['Field Range'][i]):
            value['Field Range'] = f"[{value['Size'] - 1}:0]"
        else:
            value['Field Range'] = regmap_dict['Field Range'][i]

        if key in regmap_normalized:
            regmap_normalized[key].append(value)
        else:
            regmap_normalized[key] = [value]

    # Sort each register's bitfield list by bit positions in descending order
    regmap_normalized = {
        regname: sorted(bitfields, reverse=True, key=lambda field: field['Bit Position'])
        for regname, bitfields in regmap_normalized.items()
    }

    reglist_tmp = reglist.set_index('Register Name', verify_integrity=True).T.to_dict()

    # Sort register by ascending address
    reglist_normalized = sorted(reglist_tmp.items(),
                                key=lambda item: int(item[1]['Address'], 16))
    reglist_normalized = list(map(lambda e: (escape_latex(e[0]), e[1]),
                                  reglist_normalized))

    return (reglist_normalized, regmap_normalized, size)
