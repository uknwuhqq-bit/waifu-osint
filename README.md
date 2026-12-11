waifu-osint est un outil Python en ligne de commande permettant de rechercher et de collecter des informations publiques sur des projets open source.
Sources disponibles
GitHub
GitLab
Gitee
SourceForge
PyPI
NPM


1: Cloner le dépôt:
git clone https://github.com/uknwuhqq-bit/waifu-osint.git
cd waifu-osint

2:python3 -m venv venv

3:Activer l'environnement:
source venv/bin/activate
4:  Installer les dépendances:
pip install -r requirements.txt
5:

Un token GitHub est facultatif. Il peut être utilisé pour augmenter les limites de requêtes de l'API GitHub.
Ne publiez jamais votre token dans le dépôt.
Stockage
Les résultats sont enregistrés dans une base SQLite :
data/osint.db
Dépendances
Python 3
requests
Utilisation responsable
waifu-osint collecte des informations publiquement accessibles sur des projets open source. Respectez les conditions d'utilisation des plateformes et leurs limites de requêtes.
