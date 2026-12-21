#!/bin/bash
sudo systemctl start inudoge.service || {
    status=$?
    systemctl status inudoge.service || :
    journalctl -u inudoge.service -n 100 --no-pager || :
    exit "$status"
}
