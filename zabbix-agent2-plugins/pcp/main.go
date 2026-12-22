// Generic Zabbix Agent 2 external plugin for Performance Co-Pilot (PCP).
// Connects persistently to pmcd via libpcp (Unix socket "local:" by default),
// supports ANY present and future PMDA and derived metrics without recompilation.
//
// Exported keys:
//   - pcp.fetch[<profile_or_metric_list>]
//   - pcp.get[<metric>,<instance>,<mode>]
//   - pcp.discovery[<metric_or_prefix.>]
//   - pcp.pmda.list
//
// SPDX-License-Identifier: MIT
package main

import (
	"errors"
	"flag"
	"fmt"
	"os"
	"strings"
	"sync"

	"golang.zabbix.com/sdk/conf"
	"golang.zabbix.com/sdk/errs"
	"golang.zabbix.com/sdk/plugin"
	"golang.zabbix.com/sdk/plugin/container"
)

const (
	pluginName   = "PCP"
	majorVersion = 1
	minorVersion = 0
	patchVersion = 0
)

type pluginOptions struct {
	Host        string `conf:"default=local:"`
	DerivedPath string `conf:"default="`
	ProfilesDir string `conf:"default=/etc/zabbix/pcp-profiles"`
	Timeout     int    `conf:"range=1:30,default=5"`
}

type pcpPlugin struct {
	plugin.Base
	mu      sync.Mutex // protects options and client (Configure vs concurrent Export)
	options pluginOptions
	client  *pcpClient
}

var impl pcpPlugin

func (p *pcpPlugin) Configure(global *plugin.GlobalOptions, private interface{}) {
	p.mu.Lock()
	defer p.mu.Unlock()
	if err := conf.Unmarshal(private, &p.options); err != nil {
		p.Errf("cannot unmarshal configuration options: %s", err.Error())
	}
	if p.options.Host == "" {
		p.options.Host = defaultHost
	}
	if p.options.ProfilesDir == "" {
		p.options.ProfilesDir = defaultProfilesDir
	}
	// The Timeout option bounds every connection/request to pmcd (it was
	// declared but never applied: a hung pmcd blocked the plugin forever).
	applyRequestTimeout(p.options.Timeout)
	// Release the previous pmcd context before replacing the client (config reload).
	if p.client != nil {
		p.client.Close()
	}
	p.client = newPCPClient(p.options.Host, p.options.DerivedPath, p.options.ProfilesDir)
}

func (p *pcpPlugin) Validate(private interface{}) error {
	var opts pluginOptions
	return conf.Unmarshal(private, &opts)
}

func (p *pcpPlugin) ensureClient() *pcpClient {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.client == nil {
		if p.options.Host == "" {
			p.options.Host = defaultHost
		}
		applyRequestTimeout(p.options.Timeout)
		p.client = newPCPClient(p.options.Host, p.options.DerivedPath, p.options.ProfilesDir)
	}
	return p.client
}

func (p *pcpPlugin) Export(key string, params []string, _ plugin.ContextProvider) (interface{}, error) {
	cli := p.ensureClient()

	switch key {
	case "pcp.fetch":
		// Allow passing multiple Zabbix params (e.g. pcp.fetch[m1,m2,m3]) or single profile name
		spec, err := parseFetchParams(params)
		if err != nil {
			return nil, err
		}
		return cli.Fetch(spec), nil

	case "pcp.get":
		metric, inst, mode, err := parseGetParams(params)
		if err != nil {
			return nil, err
		}
		return cli.Get(metric, inst, mode)

	case "pcp.discovery":
		if len(params) != 1 || strings.TrimSpace(params[0]) == "" {
			return nil, errors.New("expected 1 parameter: metric name or PMNS prefix ending with '.'")
		}
		return cli.Discovery(params[0])

	case "pcp.pmda.list":
		if len(params) > 0 && strings.TrimSpace(params[0]) != "" {
			return nil, errors.New("pcp.pmda.list takes no parameters")
		}
		return cli.ListPMDAs()

	default:
		return nil, fmt.Errorf("unsupported item key: %s", key)
	}
}

func runCLITest(cmd, host, derived, profiles string) int {
	applyRequestTimeout(defaultTimeoutSec)
	cli := newPCPClient(host, derived, profiles)
	defer cli.Close()
	kind, arg, hasArg := splitTestCmd(cmd)
	switch kind {
	case "fetch":
		if !hasArg || arg == "" {
			fmt.Fprintln(os.Stderr, "usage: --test=fetch:<profile_or_metrics>")
			return 2
		}
		fmt.Println(cli.Fetch(arg))
		return 0
	case "get":
		parts := strings.Split(arg, ",")
		metric := parts[0]
		inst, mode := "", "auto"
		if len(parts) >= 2 {
			inst = parts[1]
		}
		if len(parts) >= 3 {
			mode = parts[2]
		}
		out, err := cli.Get(metric, inst, mode)
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}
		fmt.Println(out)
		return 0
	case "discovery":
		out, err := cli.Discovery(arg)
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}
		fmt.Println(out)
		return 0
	case "pmdas":
		out, err := cli.ListPMDAs()
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			return 1
		}
		fmt.Println(out)
		return 0
	default:
		fmt.Fprintf(os.Stderr, "unknown --test mode %q (use fetch:..., get:..., discovery:..., pmdas)\n", cmd)
		return 2
	}
}

func main() {
	testCmd := flag.String("test", "", "CLI test mode: fetch:<spec>, get:<metric[,inst[,mode]]>, discovery:<target>, pmdas")
	testHost := flag.String("host", "local:", "PCP hostspec for --test mode")
	testDerived := flag.String("derived", "", "Extra PCP derived metrics path for --test mode (optional; /etc/pcp/derived is auto-loaded by libpcp)")
	testProfiles := flag.String("profiles", "/etc/zabbix/pcp-profiles", "Profiles directory for --test mode")

	// Parse CLI test flags only if invoked with --test (otherwise leave flags to Zabbix SDK).
	for _, a := range os.Args[1:] {
		if strings.HasPrefix(a, "--test") || strings.HasPrefix(a, "-test") {
			flag.Parse()
			os.Exit(runCLITest(*testCmd, *testHost, *testDerived, *testProfiles))
		}
	}

	if err := plugin.RegisterMetrics(
		&impl,
		pluginName,
		"pcp.fetch", "Fetch a profile or list/prefix of PCP metrics in a single atomic pmFetch call.",
		"pcp.get", "Fetch a single PCP metric value (any PMDA).",
		"pcp.discovery", "Discover instances of a PCP metric or metrics under a PMNS prefix.",
		"pcp.pmda.list", "Discover all active PCP PMDAs.",
	); err != nil {
		fmt.Fprintf(os.Stderr, "failed to register metrics: %s\n", err)
		os.Exit(1)
	}

	h, err := container.NewHandler(pluginName)
	if err != nil {
		fmt.Fprintf(os.Stderr, "failed to create plugin handler: %s\n", err)
		os.Exit(1)
	}
	impl.Logger = h

	if err := h.Execute(); err != nil {
		panic(errs.Wrap(err, "failed to execute plugin handler"))
	}
}
