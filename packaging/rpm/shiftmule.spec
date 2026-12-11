Name:           shiftmule
Version:        0.1.0
Release:        3%{?dist}
Summary:        ShiftMule operator-readable deploy and runbook control plane

License:        MIT
URL:            https://github.com/jimmershere/shiftmule

# Current codebase requires Python 3.12+. On RHEL8 this usually means a custom
# builder/runtime or an internal python3.12 package stream.
BuildRequires:  python3.12
BuildRequires:  python3.12-pip
BuildRequires:  python3.12-setuptools
BuildRequires:  python3.12-wheel
BuildRequires:  python3.12-devel
BuildRequires:  rpm-build
Requires:       /bin/bash
Requires:       python3.12
Requires:       openssh-clients
Requires:       rsync
Requires:       findutils

Source0:        %{name}-%{version}.tar.gz

%global debug_package %{nil}
%global _build_id_links none
%global app_root /opt/shiftmule
%global app_lib %{app_root}/app
%global app_venv %{app_root}/venv

%description
ShiftMule is a Python-based deployment and operator control plane for generating
plans, validating deploys, and running controlled workflow operations.

This first RPM scaffold installs ShiftMule under /opt/shiftmule, exposes /usr/bin/shiftmule,
and provisions /etc/shiftmule and /var/lib/shiftmule for runtime configuration and data.

%prep
%autosetup -n %{name}-%{version}

%build
# Python dependencies are installed into the packaged application virtualenv
# during %%install so the wrapper always runs against /opt/shiftmule/venv.

%install
rm -rf %{buildroot}
install -d %{buildroot}%{app_lib}
cp -a bin docs examples src %{buildroot}%{app_lib}/
install -m 0644 pyproject.toml %{buildroot}%{app_lib}/pyproject.toml
install -m 0644 README.md %{buildroot}%{app_lib}/README.md
install -m 0644 CONTRIBUTING.md %{buildroot}%{app_lib}/CONTRIBUTING.md

python3.12 -m venv --copies %{buildroot}%{app_venv}
%{buildroot}%{app_venv}/bin/python -m pip install --disable-pip-version-check --upgrade pip setuptools wheel
%{buildroot}%{app_venv}/bin/python -m pip install --disable-pip-version-check %{buildroot}%{app_lib}
rm -rf %{buildroot}%{app_lib}/build %{buildroot}%{app_lib}/src/*.egg-info
grep -RIl "%{buildroot}" %{buildroot}%{app_venv} | xargs -r sed -i "s#%{buildroot}##g"

install -d %{buildroot}%{_bindir}
install -m 0755 packaging/common/shiftmule-wrapper %{buildroot}%{_bindir}/shiftmule

install -d %{buildroot}%{_sysconfdir}/shiftmule
install -m 0644 packaging/rpm/shiftmule.ini %{buildroot}%{_sysconfdir}/shiftmule/shiftmule.ini.example

install -d %{buildroot}%{_sharedstatedir}/shiftmule
install -d %{buildroot}%{_docdir}/%{name}
install -m 0644 packaging/rpm/README.md %{buildroot}%{_docdir}/%{name}/
%check
SHIFTMULE_HOME=%{buildroot}%{app_root} %{buildroot}%{_bindir}/shiftmule --help >/dev/null
SHIFTMULE_HOME=%{buildroot}%{app_root} %{buildroot}%{_bindir}/shiftmule help >/dev/null

%files
%doc %{_docdir}/%{name}/README.md
%dir %{app_root}
%{app_lib}
%{app_venv}
%{_bindir}/shiftmule
%dir %{_sysconfdir}/shiftmule
%config(noreplace) %{_sysconfdir}/shiftmule/shiftmule.ini.example
%dir %{_sharedstatedir}/shiftmule

%changelog
* Wed Jun 24 2026 ShiftMule Maintainers <clem@portwright.io> - 0.1.0-3
- Correct license metadata to MIT and set canonical project URL
- Use neutral org maintainer alias (clem@portwright.io)
- Runtime dependency surface is now PyYAML only (Textual TUI is an optional
  pip extra); an air-gapped, pip-free zipapp build is also available via
  `make zipapp` (see packaging/zipapp)
* Mon Jun 01 2026 ShiftMule Maintainers <clem@portwright.io> - 0.1.0-2
- Align RPM application bundle with Debian packaging layout and add smoke checks
* Tue Apr 21 2026 ShiftMule Maintainers <clem@portwright.io> - 0.1.0-1
- Initial RPM packaging scaffold
