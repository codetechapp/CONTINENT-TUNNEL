#!/bin/bash
# CONTINENT TUNNEL Telegram Bot Panel - Méthode fiable (systemd)

clear
LN='\e[38;5;39m'
BG='\e[48;5;24m'
NC='\e[0m'
GR='\e[32m'
RD='\e[31m'

continent_bot_panel() {
    echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
    echo -e "${LN}┃${NC} ${BG}         🜲 CONTINENT TUNNEL TELEGRAM BOT PANEL     ${NC} ${LN}┃${NC}"
    echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
    echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
    echo -e "${LN}┃${NC}"
    echo -e "${LN}┃${NC} [01] • Install / Configure Telegram Bot"
    echo -e "${LN}┃${NC} [02] • Stop Telegram Bot"
    echo -e "${LN}┃${NC} [03] • Bot Status"
    echo -e "${LN}┃${NC}"
    echo -e "${LN}┃${NC} [00] • Back to Main Menu"
    echo -e "${LN}┗━━━━━━━━━━━━━━━━━🜲 CONTINENT TUNNEL.━━━━━━━━━━━━━━━━━━┛${NC}"
    echo ""
    read -p " Select option : " tgopt
    echo ""

    case $tgopt in
        1 | 01)
            mkdir -p /etc/continent_bot

            while true; do
                read -p "Enter your Telegram User ID (numbers only): " TG_USERID
                if [[ "$TG_USERID" =~ ^[0-9]+$ ]] && [ ${#TG_USERID} -ge 6 ]; then
                    break
                else
                    echo -e "${RD}Invalid User ID! Must be numbers only (min 6 digits).${NC}"
                fi
            done

            while true; do
                read -p "Enter your Bot Token: " TG_TOKEN
                if [[ "$TG_TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]]; then
                    break
                else
                    echo -e "${RD}Invalid Token format! Example: 123456:ABCDEF...${NC}"
                fi
            done

            cat > /etc/continent_bot/config.json << EOF
{
    "bot_token": "$TG_TOKEN",
    "super_admin": $TG_USERID
}
EOF

            cat > /etc/systemd/system/continentbot.service << 'EOF'
[Unit]
Description=CONTINENT TUNNEL Telegram Bot
After=network.target
Wants=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/etc/continent_bot
ExecStart=/usr/bin/python3 -u /etc/continent_bot/continentbot.py
Restart=always
RestartSec=10
KillMode=process
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

            if [ ! -f /etc/continent_bot/continentbot.py ]; then
                echo -e "${RD}⚠️  continentbot.py not found in /etc/continent_bot/${NC}"
                echo -e "${RD}Downloading it now...${NC}"
                [ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
                wget -q -O /etc/continent_bot/continentbot.py "${SERVER_HOST}/menu/continentbot.py"
                chmod +x /etc/continent_bot/continentbot.py
                if [ ! -f /etc/continent_bot/continentbot.py ]; then
                    echo -e "${RD}❌ Failed to download continentbot.py${NC}"
                    read -p "Press Enter to return... "
                    clear
                    continent_bot_panel
                    return
                fi
                echo -e "${GR}✅ continentbot.py downloaded successfully${NC}"
            fi

            systemctl daemon-reload
            systemctl enable --now continentbot.service

            echo -e "${GR}✅ Telegram Bot configured and started!${NC}"
            echo -e "${GR}Check status with: systemctl status continentbot${NC}"
            read -p "Press Enter to return... "
            clear
            menu
            ;;

        2 | 02)
            systemctl stop continentbot.service 2>/dev/null
            systemctl disable continentbot.service 2>/dev/null
            echo -e "${GR}✅ Telegram Bot stopped and disabled.${NC}"
            read -p "Press Enter to return... "
            clear
            menu
            ;;

        3 | 03)
            echo -e "${LN}┏━━━━━━━━━━━━━━━━━🜲 CONTINENT TUNNEL.━━━━━━━━━━━━━━━━━━┓${NC}"
            systemctl status continentbot.service --no-pager -l
            echo -e "${LN}┗━━━━━━━━━━━━━━━━━🜲 CONTINENT TUNNEL.━━━━━━━━━━━━━━━━━━┛${NC}"
            read -p "Press Enter to return... "
            clear
            continent_bot_panel
            ;;

        0 | 00)
            clear
            menu
            ;;

        *)
            clear
            continent_bot_panel
            ;;
    esac
}

continent_bot_panel
