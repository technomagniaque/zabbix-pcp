package main

import (
	"errors"
	"flag"
	"fmt"
	"os"

	"golang.zabbix.com/sdk/conf"
	"golang.zabbix.com/sdk/errs"
	"golang.zabbix.com/sdk/plugin"
	"golang.zabbix.com/sdk/plugin/container"
)

const (
	pluginName    = "LinuxTelemetry"
	pluginVersion = "1.0.0"
	defaultCfg    = "/etc/default/zabbix-telemetry"
)

type Options struct {
	Timeout    int    `conf:"optional,range=1:30"`
	Capacity   int    `conf:"optional,range=1:100"`
	ConfigFile string `conf:"optional,default=/etc/default/zabbix-telemetry"`
}

type Plugin struct {
	plugin.Base
	options Options
}

func (p *Plugin) Configure(global *plugin.GlobalOptions, options any) {
	if err := conf.Unmarshal(options, &p.options); err != nil {
		p.Errf("cannot unmarshal configuration options: %s", err)
	}
	if p.options.ConfigFile == "" {
		p.options.ConfigFile = defaultCfg
	}
}

func (p *Plugin) Validate(options any) error {
	var o Options
	return conf.Unmarshal(options, &o)
}

func (p *Plugin) Export(key string, params []string, _ plugin.ContextProvider) (any, error) {
	mode := "fast"
	if len(params) > 2 {
		return nil, errors.New("too many parameters")
	}
	if len(params) >= 1 && params[0] != "" {
		mode = params[0]
	}
	switch key {
	case "linux.telemetry":
		switch mode {
		case "fast":
			return collectLinuxFast()
		case "slow":
			return collectLinuxSlow()
		case "temp.discovery":
			return discoverLinuxTemps()
		case "cpu1_temp", "cpu2_temp":
			return readSingleTemp(mode, "")
		case "temp":
			if len(params) < 2 || params[1] == "" {
				return nil, errors.New("missing sensor id for linux.telemetry[temp,<id>]")
			}
			return readSingleTemp("temp", params[1])
		default:
			return nil, fmt.Errorf("unsupported mode %q (expected fast, slow, temp.discovery, cpu1_temp, cpu2_temp, or temp)", mode)
		}
	case "nas.telemetry":
		cfg := p.options.ConfigFile
		if cfg == "" {
			cfg = defaultCfg
		}
		switch mode {
		case "fast":
			return collectNASFast(cfg)
		case "slow":
			return collectNASSlow(cfg)
		default:
			return nil, fmt.Errorf("unsupported mode %q (expected fast or slow)", mode)
		}
	default:
		return nil, fmt.Errorf("unsupported key %q", key)
	}
}

func main() {
	testKey := flag.String("test", "", "run a single collection locally and print JSON (linux.fast, linux.slow, nas.fast, nas.slow)")
	cfgPath := flag.String("config", defaultCfg, "path to /etc/default/zabbix-telemetry for --test")
	flag.Parse()

	if *testKey != "" {
		var (
			out string
			err error
		)
		switch *testKey {
		case "linux.fast":
			out, err = collectLinuxFast()
		case "linux.slow":
			out, err = collectLinuxSlow()
		case "linux.temps":
			out, err = discoverLinuxTemps()
		case "nas.fast":
			out, err = collectNASFast(*cfgPath)
		case "nas.slow":
			out, err = collectNASSlow(*cfgPath)
		default:
			fmt.Fprintf(os.Stderr, "unknown --test mode %q\n", *testKey)
			os.Exit(2)
		}
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			os.Exit(1)
		}
		fmt.Println(out)
		return
	}

	var impl Plugin
	if err := plugin.RegisterMetrics(
		&impl,
		pluginName,
		"linux.telemetry", "Linux kernel and hardware telemetry JSON (fast|slow).",
		"nas.telemetry", "Linux ZFS storage and file services telemetry JSON (fast|slow).",
	); err != nil {
		panic(errs.Wrap(err, "failed to register metrics"))
	}

	h, err := container.NewHandler(pluginName)
	if err != nil {
		panic(errs.Wrap(err, "failed to create plugin handler"))
	}
	impl.Logger = h
	if err := h.Execute(); err != nil {
		panic(errs.Wrap(err, "failed to execute plugin handler"))
	}
}
