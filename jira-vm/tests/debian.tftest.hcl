# Requires vCenter read access. Uses Terraform's in-memory test state.
run "debian_shared_storage" {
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
    condition     = length(data.vsphere_host.local) == 0 && data.vsphere_datastore.datastore.name == "NFS-Shared-DS01"
    error_message = "Debian must use shared DS01 with DRS placement."
  }
}

run "resize_preserves_existing_datastore" {
  command = plan
  variables {
    vm_os           = "Debian 13"
    vm_name         = "DEB-PLAN-CHECK"
    vm_hostname     = "deb-plan-check"
    vm_network      = "NESTED-MGMT"
    vm_cpu          = 4
    vm_memory       = 2048
    vm_datastore_id = "datastore-22018"
  }
  assert {
    condition     = local.selected_datastore_id == var.vm_datastore_id && length(data.vsphere_host.local) == 0
    error_message = "A resize must keep the live datastore without pinning a host."
  }
}
