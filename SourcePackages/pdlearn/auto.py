

import sys

from pdlearn import globalvar


def get_docker_mode():
    return globalvar.nohead


def prompt(prompt_str):
    if get_docker_mode() == False:
        try:
            if not sys.stdin.isatty():
                return None
        except Exception:
            return None
        return input(prompt_str)
    else:
        pass

