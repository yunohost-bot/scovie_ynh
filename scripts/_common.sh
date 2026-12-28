#!/bin/bash

#=================================================
# COMMON VARIABLES AND CUSTOM HELPERS
#=================================================

ynh_current_host=$(cat /etc/yunohost/current_host)

# ARGUMENTS FROM CONFIG PANEL

# 'debug_enabled' -> '__DEBUG_ENABLED__' -> settings.DEBUG
debug_enabled="0"

# 'log_level' -> '__LOG_LEVEL__' -> settings.LOG_LEVEL
log_level="WARNING"

# 'admin_email' -> '__ADMIN_EMAIL__' add in settings.ADMINS
admin_email="${admin}@${domain}"

# 'default_from_email' -> '__DEFAULT_FROM_EMAIL__' -> settings.DEFAULT_FROM_EMAIL
default_from_email="${app}@${domain}"

log_path=/var/log/$app
log_file="${log_path}/${app}.log"

_install_scovie_venv() {
    local build_dir
    build_dir=$(mktemp -d "$install_dir/.build.XXXXXXXX")

    # The Django integration only checks the login name, never the LDAP password.
    ynh_app_setting_set --key=auth_header --value=basic-without-password
    # Permissions were provisioned before the app setting existed.
    yunohost app ssowatconf
    ynh_setup_source --dest_dir="$build_dir/scovie" --source_id=main
    ynh_setup_source --dest_dir="$build_dir/pillow" --source_id=pillow

    # Refuse to build an unpatched Pillow if a helper only warns about patch failure.
    echo "d697d3af7939a965bd9d1d8778b4e5a65d9393cbaa9b74f8146e1f6a3de7d1dc  $build_dir/pillow/src/_imagingmath.c" | sha256sum --check
    sed -i 's/^__version__ = "13.0.0"$/__version__ = "13.0.0+ynh.1"/' "$build_dir/pillow/src/PIL/_version.py"

    # The upstream sdist pins Pillow 9 and pip 23. Adjust only its packaging metadata.
    sed -i -e 's/\r$//' \
        -e 's/^version = "0.0.5"$/version = "0.0.5+ynh.1"/' \
        -e 's/^python = .*/python = ">=3.11,<4"/' \
        -e 's/^pillow = .*/pillow = "==13.0.0+ynh.1"/' \
        -e '/^pip = /d' "$build_dir/scovie/pyproject.toml"

    chown -R "$app:" "$build_dir"
    ynh_exec_as_app python3 -m venv "$install_dir/venv"
    venvpython="$install_dir/venv/bin/python3"
    ynh_config_add --template="requirements.txt" --destination="$install_dir/requirements.txt"
    ynh_exec_as_app "$venvpython" -m pip install --no-deps --require-hashes -r "$install_dir/requirements.txt"
    ynh_exec_as_app env MAX_CONCURRENCY=2 "$venvpython" -m pip install --no-deps --no-cache-dir "$build_dir/pillow" "$build_dir/scovie"
    ynh_exec_as_app "$venvpython" -m pip check
    ynh_exec_as_app "$venvpython" -c 'from PIL import Image, ImageMath; Image.new("RGB", (1, 1)).load()'
    ynh_safe_rm "$build_dir"
}
