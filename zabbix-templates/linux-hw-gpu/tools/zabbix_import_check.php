<?php
// Usage: php zabbix_import_check.php <zabbix_ui_dir> <symfony_yaml_dir> <template.yaml>
// <zabbix_ui_dir>: the ui/ directory of a Zabbix source tree (release/7.0, release/8.0...).
// Also parses every trigger expression, item key and interval with the frontend parsers
// used by the API (CExpressionParser + CExpressionValidator, CItemKey, CUpdateIntervalParser).
// SPDX-License-Identifier: MIT
// Runs the same pre-database import pipeline as CConfiguration::import()
// (reader -> strict validator -> version converters -> constants -> defaults -> normalizer -> adapter).
error_reporting(E_ALL);
set_error_handler(function ($no, $str, $file, $line) {
	if ($no === E_USER_DEPRECATED || $no === E_DEPRECATED) return true;
	throw new ErrorException($str, 0, $no, $file, $line);
});

[$self, $ui, $sy, $file] = $argv;

if (!function_exists('_')) { function _($s) { return $s; } }
function _s($s, ...$a) { return vsprintf($s, $a); }
function _n($a, $b, $n) { return $n == 1 ? $a : $b; }
if (!function_exists('_params')) { function _params($f, array $a) { return vsprintf($f, $a); } }
if (!function_exists('trigger_deprecation')) { function trigger_deprecation(...$a) {} }

// Zabbix requires bcmath (time shifts such as now-5m); plain PHP images do not have it. Integers only here.
if (!function_exists('bccomp')) {
	function bccomp($a, $b) {
		if (!preg_match('/^-?\d+$/', $a.'') || !preg_match('/^-?\d+$/', $b.'')) throw new Exception('bccomp: integers only');
		return (int) $a <=> (int) $b;
	}
}

spl_autoload_register(function ($class) use ($ui, $sy) {
	if (strpos($class, 'Symfony\\Component\\Yaml\\') === 0) {
		$rel = str_replace('\\', '/', substr($class, strlen('Symfony\\Component\\Yaml\\')));
		require $sy.'/'.$rel.'.php';
		return;
	}
	static $map = null;
	if ($map === null) {
		$map = [];
		$it = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($ui.'/include/classes'));
		foreach ($it as $f) {
			if (substr($f, -4) === '.php') $map[basename($f, '.php')] = (string) $f;
		}
	}
	if (isset($map[$class])) require $map[$class];
});

require $ui.'/include/defines.inc.php';
require $ui.'/include/func.inc.php';

$source = file_get_contents($file);
$reader = CImportReaderFactory::getReader('yaml');
$data = $reader->read($source);

$vf = new CImportValidatorFactory('yaml');
$cf = new CImportConverterFactory();
// The top-level validator class was renamed across releases.
foreach (['CImportValidator', 'CImportXmlValidator', 'CXmlValidator'] as $cls) {
	if (class_exists($cls) && is_subclass_of($cls, 'CXmlValidatorGeneral') || class_exists($cls) && is_subclass_of($cls, 'CImportValidatorGeneral')) {
		$validator = new $cls($vf, 'yaml');
		break;
	}
}

$data = $validator->setStrict(true)->validate($data, '/');
foreach ($cf::getSequentialVersions() as $version) {
	if ($data['zabbix_export']['version'] !== $version) continue;
	$data = $cf->getObject($version)->convert($data);
	$data = $validator->setStrict(false)->validate($data, '/');
}
$schema = $vf->getObject(ZABBIX_EXPORT_VERSION)->getSchema();
$data = (new CConstantImportConverter($schema))->convert($data);
$data = (new CDefaultImportConverter($schema))->convert($data);
$data = (new CImportDataNormalizer($schema))->normalize($data);
$adapter = new CImportDataAdapter();
$adapter->load($data);


$errors = [];
function check_expr($expr, $lld, $what) {
	global $errors;
	if ($expr === '') return;
	$p = new CExpressionParser(['usermacros' => true, 'lldmacros' => $lld]);
	if ($p->parse($expr) != CParser::PARSE_SUCCESS) { $errors[] = "$what: ".$p->getError(); return; }
	$v = new CExpressionValidator(['usermacros' => true, 'lldmacros' => $lld]);
	if (!$v->validate($p->getResult()->getTokens())) $errors[] = "$what: ".$v->getError();
}
function check_item($item, $lld) {
	global $errors;
	$kp = new CItemKey();
	if ($kp->parse($item['key_']) != CParser::PARSE_SUCCESS) $errors[] = "key {$item['key_']}: ".$kp->getError();
	if ((int) $item['type'] !== ITEM_TYPE_DEPENDENT && (int) $item['type'] !== ITEM_TYPE_TRAPPER && (int) $item['type'] !== ITEM_TYPE_SNMPTRAP) {
		$ip = new CUpdateIntervalParser(['usermacros' => true, 'lldmacros' => $lld]);
		if ($ip->parse($item['delay']) != CParser::PARSE_SUCCESS) $errors[] = "delay of {$item['key_']}: {$item['delay']}";
	}
	foreach (['history', 'trends'] as $f) {
		$sp = new CSimpleIntervalParser(['usermacros' => true, 'lldmacros' => $lld]);
		if (isset($item[$f]) && $item[$f] !== '0' && $sp->parse($item[$f]) != CParser::PARSE_SUCCESS)
			$errors[] = "$f of {$item['key_']}: {$item[$f]}";
	}
}
$n_expr = 0;
foreach ($adapter->getTriggers() as $t) {
	check_expr($t['expression'], false, "trigger '{$t['description']}'");
	check_expr($t['recovery_expression'] ?? '', false, "recovery of '{$t['description']}'");
	$n_expr++;
}
foreach ($adapter->getItems() as $h) foreach ($h as $i) check_item($i, false);
foreach ($adapter->getDiscoveryRules() as $h) foreach ($h as $r) {
	check_item($r, false);
	foreach ($r['item_prototypes'] as $i) check_item($i, true);
	foreach ($r['trigger_prototypes'] as $t) {
		check_expr($t['expression'], true, "prototype '{$t['description']}'");
		check_expr($t['recovery_expression'] ?? '', true, "recovery of prototype '{$t['description']}'");
		$n_expr++;
	}
}
if ($errors) { fwrite(STDERR, "FAIL\n".implode("\n", $errors)."\n"); exit(1); }

$t = $adapter->getTemplates();
$n_items = 0; foreach ($adapter->getItems() as $h) $n_items += count($h);
$n_lld = 0; $n_proto = 0; $n_tproto = 0; $n_gproto = 0;
foreach ($adapter->getDiscoveryRules() as $h) foreach ($h as $r) {
	$n_lld++; $n_proto += count($r['item_prototypes']); $n_tproto += count($r['trigger_prototypes']);
	$n_gproto += count($r['graph_prototypes']);
}
printf("OK Zabbix %s (%d expressions parsed): version %s -> %s ; templates=%d items=%d triggers=%d lld=%d item_prototypes=%d trigger_prototypes=%d graph_prototypes=%d\n",
	ZABBIX_EXPORT_VERSION, $n_expr, (Symfony\Component\Yaml\Yaml::parse($source)['zabbix_export']['version'] ?? '?'), $data['zabbix_export']['version'] ?? ZABBIX_EXPORT_VERSION,
	count($t), $n_items, count($adapter->getTriggers()), $n_lld, $n_proto, $n_tproto, $n_gproto);
