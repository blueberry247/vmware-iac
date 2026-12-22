# Requires vCenter read access. Uses Terraform's in-memory test state.
run "debian_local_storage" {
  command = plan
  variables {
    vm_os       = "Debian 13"
    vm_name     = "DEB-PLAN-CHECK"
    vm_hostname = "deb-plan-check"
    vm_network  = "FB-MgmtPG"
    vm_cpu      = 2
    vm_memory   = 2048
  }
  assert {
    condition     = data.vsphere_host.local.name == "esxi-3.blue.local" && data.vsphere_datastore.datastore.name == "ESXi-03-Local-DS01"
    error_message = "The Debian plan must resolve the default host and local datastore."
  }
}
