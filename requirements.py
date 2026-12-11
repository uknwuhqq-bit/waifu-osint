PROJECT_TREE = r"""osint-oss/
├── setup.sh          
├── run.sh            
├── main.py
├── requirements.txt
├── collectors/
│   ├── __init__.py
│   ├── base.py
│   ├── github_collector.py
│   ├── gitlab_collector.py
│   ├── gitee_collector.py
│   ├── sourceforge_collector.py
│   ├── pypi_collector.py
│   └── npm_collector.py
├── core/
│   ├── __init__.py
│   ├── models.py
│   ├── database.py
│   └── export.py
└── data/
"""
SETUP_SH = r'''#!/usr/bin/env bash
# Installation automatique du projet OSINT OSS.
# Usage : ./setup.sh

set -e  # arrêt dès qu'une commande échoue

echo "=== Installation OSINT OSS ==="

# 1. Vérifie que Python 3 est présent
if ! command -v python3 &> /dev/null; then
    echo "Erreur : python3 n'est pas installé."
    echo "  Debian/Ubuntu : sudo apt install python3 python3-venv python3-pip"
    echo "  macOS         : brew install python3"
    echo "  Windows       : télécharge sur https://python.org (coche 'Add to PATH')"
    exit 1
fi

# 2. Vérifie que pip est présent
if ! python3 -m pip &> /dev/null; then
    echo "Erreur : pip manque. Relance : python3 -m ensurepip --upgrade"
    exit 1
fi

# 3. Crée l'environnement virtuel s'il n'existe pas
if [ ! -d "venv" ]; then
    echo "Création de l'environnement virtuel..."
    python3 -m venv venv
fi

# 4. Active le venv pour ce script
source venv/bin/activate    # Windows (Git Bash) : source venv/Scripts/activate

# 5. Installe les dépendances
echo "Installation des dépendances..."
pip install --upgrade pip
pip install -r requirements.txt

# 6. Rend les scripts exécutables
chmod +x run.sh

echo ""
echo "=== Installation terminée ==="
echo "Pour utiliser le projet :"
echo "  source venv/bin/activate          # active le venv (à faire dans chaque terminal)"
echo "  python main.py collect \"osint\"    # première collecte"
echo "  ./run.sh                          # ou le script tout-en-un"'''

RUN_SH = r'''#!/usr/bin/env bash
# Lancement des commandes courantes sans retaper les arguments.
# Usage :
#   ./run.sh install           -> refait l'installation
#   ./run.sh collect "osint" 200 [sources]   -> collecte (sources optionnelles, ex: "github,gitlab")
#   ./run.sh search "keylogger" 20           -> recherche locale
#   ./run.sh stats              -> statistiques de la base
#   ./run.sh export csv         -> export CSV
#   ./run.sh export json        -> export JSON

set -e
cd "$(dirname "$0")"   # se place toujours à la racine du projet, peu importe d'où on lance

# Active le venv s'il existe
if [ -d "venv" ]; then
    source venv/bin/activate    # Windows (Git Bash) : source venv/Scripts/activate
fi

CMD="$1"
shift || true

case "$CMD" in
    install)
        ./setup.sh
        ;;
    collect)
        QUERY="$1"; LIMIT="${2:-200}"; SOURCES="${3:-}"
        if [ -n "$SOURCES" ]; then
            python3 main.py collect "$QUERY" --limit "$LIMIT" --sources "$SOURCES"
        else
            python3 main.py collect "$QUERY" --limit "$LIMIT" --sources github,gitlab,gitee,sourceforge,npm
        fi
        ;;
    search)
        python3 main.py search "$1" --top "${2:-20}"
        ;;
    stats)
        python3 main.py stats
        ;;
    export)
        FORMAT="${1:-json}"
        python3 main.py export --format "$FORMAT" --output "export.$FORMAT"
        ;;
    *)
        echo "Commandes : install | collect <query> [limit] [sources] | search <kw> [top] | stats | export <json|csv>"
        exit 1
        ;;
esac
'''