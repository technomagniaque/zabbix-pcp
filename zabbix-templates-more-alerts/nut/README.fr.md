# NUT UPS by Zabbix agent, plus d'alertes (FR)

Template Zabbix (export `7.0`) pour tous les appareils d'un ou de plusieurs serveurs [Network UPS Tools](https://networkupstools.org/) :
onduleurs, PDU, alimentations. Il prévient quand le courant manque, quand la batterie ne tiendra pas et quand rien n'arrêterait vos
machines. C'est le [template normal](../../zabbix-templates/nut/), avec les mêmes éléments et les mêmes clés, et **28 alertes de plus**.

> Un hôte prend cette version **ou** la version normale, jamais les deux. Pour choisir, et pour passer de l'une à l'autre sans perdre
> l'historique : [guide (anglais)](../README.md). Chaque alerte ajoutée, son seuil et sa raison : [COMPARISON.md](COMPARISON.md) (anglais).

## Régler d'abord le délai de votre site

Deux façons d'utiliser un onduleur sont bonnes, et une seule macro les sépare : `{$NUT.ONBATTERY.TIME.HIGH}`, la durée sur batterie qui
déclenche une alerte *High*.

| Votre site | Ce que fait `upsmon` ou `upssched` | `{$NUT.ONBATTERY.TIME.HIGH}` |
|---|---|---|
| **Arrêter tôt** : les machines s'éteignent vite, la batterie garde ensuite le réseau longtemps | Arrêt après 30 s, par exemple | `10s` à `20s`, plus court que ce délai |
| **Tenir** : les machines tournent sur batterie jusqu'à ce qu'elle soit faible | Arrêt sur « batterie faible » (LB) | `1m` (défaut) à `5m` |

Que l'onduleur coupe ensuite sa sortie (`POWERDOWNFLAG`, `killpower`) ou reste allumé ne change rien pour ce template. Si vos scripts lancent
la minuterie d'arrêt de l'onduleur sans arrêt forcé (FSD), « Output will be cut soon » part : c'est voulu.

**Une alerte ne part que si Zabbix tourne encore.** Le serveur Zabbix, le commutateur, la borne Wi-Fi et le routeur doivent être sur un
onduleur, et le serveur doit s'arrêter **après** l'envoi. S'il fait partie des machines qui s'éteignent après quelques secondes, laissez
aussi NUT vous prévenir (`NOTIFYCMD` dans `upsmon.conf`), ou surveillez le site depuis un autre.

## Ce qui marche sans le nouvel exportateur, et ce qui le demande

| | Exportateur de la version normale | Exportateur de ce dossier |
|---|---|---|
| Alertes de la version normale | oui | oui |
| Coupures, batterie, secteur, sortie | oui | oui |
| Données figées, pilote ou serveur instable, appareil disparu | oui | oui |
| Alimentations et événements matériels d'un serveur | oui | oui |
| **Aucun client `upsmon` connecté** | non (l'élément n'est pas créé) | oui |

Le nouvel exportateur envoie une demande de plus par appareil, `GET NUMLOGINS`, qui lit seulement un nombre et ne demande aucun compte.

## Installation

1. Installer ou mettre à jour l'exportateur (la configuration est gardée, l'état précédent est sauvegardé) :

```bash
sudo NUT_SERVERS=127.0.0.1 ./files/install.sh
sudo ./files/install.sh --check
```

2. Importer `template_nut_ups_zabbix_agent.yaml` et le lier à l'hôte.
3. Régler `{$NUT.SERVERS}` si les serveurs sont ailleurs, et `{$NUT.ONBATTERY.TIME.HIGH}` comme ci-dessus.

Retour arrière : `sudo ./files/install.sh --rollback`, puis lier de nouveau le template normal.

Prérequis : serveur Zabbix 7.0 ou plus récent, agent Zabbix ou agent 2, NUT 2.7 ou plus récent.

## Macros

Celles de la version normale ne changent pas. Les macros ajoutées et leurs valeurs sont dans le [README anglais](README.md#macros).

- « Battery was never tested » part sur une nouvelle installation, jusqu'au premier autotest. Le lancer à un moment où une coupure ne gêne pas.
- L'autonomie est comparée à celle d'il y a un à deux mois : cette alerte reste muette les 40 premiers jours.
- Une date de batterie écrite jour/mois/année est lue mois/jour/année, ou ignorée. Préférer `AAAA/MM/JJ`.
- « Load has suddenly dropped » part aussi quand on arrête un serveur exprès ; elle se ferme en une heure environ.

## Licence

MIT — voir [`LICENSE`](LICENSE).
