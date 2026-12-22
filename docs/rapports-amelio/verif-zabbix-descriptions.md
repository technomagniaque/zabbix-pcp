# Vérification — zabbix-descriptions (coordinateur, 2026-12-22)

Verdict : **accepté**, une description corrigée.
- Les 44 descriptions relues une à une avec leur expression ; YAML : ajouts seulement, aucun UUID, clé ni expression changé.
- Corrigé : `mikrotik-mib`, « Low RX optical power » disait « even the highest » alors que l'expression prend `min(…,5m)`.
- Codes d'état PoE, VRRP et Netwatch conformes aux tables de valeurs du template.
- `run_checks.sh` complet (import réel 7.0, 7.4, 8.0) : `qnap-qts`, `mikrotik-mib` et `linux-zfs-pcp` OK ; 10 tests OK ;
  `check_conformity.py` : 0 écart sur les 20 templates.
- Proposé, non appliqué : pour la puissance optique, `max(…,5m)` au lieu de `min(…,5m)` éviterait une alerte sur une seule
  mesure basse (changement d'expression, à décider avant publication).
