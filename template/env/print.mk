COLOR_RESET := \033[0m
COLOR_BLUE := \033[34m
define print_info
@printf '%b\\n' '$(COLOR_BLUE)[INFO]$(COLOR_RESET) $(1)'
endef
