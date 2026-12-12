.DEFAULT_GOAL := help
PYTHON ?= python3
.PHONY: help register-svg test-register-svg
help:
	@printf '  %-45s %s\n' 'make -C doc help' 'show documentation tool help' 'make -C doc test-register-svg' 'test the included register SVG renderer' 'make -C doc register-svg SPEC=<spec.json>' 'generate SVG into doc/outputs/register_svgs/'
register-svg:
	@test -n "$(SPEC)" && test -f "$(SPEC)" || { echo 'Set SPEC to an existing JSON register spec (path relative to doc/)'; exit 2; }
	@mkdir -p outputs/register_svgs
	$(PYTHON) scripts/make_bitfield_svg.py "$(SPEC)" outputs/register_svgs
test-register-svg:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m unittest discover -s scripts -p test_make_bitfield_svg.py -v
